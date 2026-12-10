"""Run the full PathSaakshi review on a DPR package folder.

    python -m pathsaakshi.pipeline data/ output/
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from . import chainage as ch
from . import extract_data as D
from . import extract_pdf as X
from . import rules as R
from .corpus import Corpus
from .model import Claim, Finding, SEVERITIES
from .textparse import find_label, values_after, num


def _pavement_report(c: Corpus) -> list[Claim]:
    if not c.has("PAV"):
        return []
    L = c.lines("PAV")
    s = find_label(L, r"^Crust Composition \(As per IRC 37")
    out = []
    if s < 0:
        return out
    seg = L[s: s + 25]
    for layer, pat in [("BC", r"^BC\b"), ("DBM", r"^DBM\b"), ("WMM", r"WMM"), ("GSB", r"^GSB\b")]:
        i = find_label(seg, pat)
        if i >= 0:
            v = values_after(seg, i, 1, window=3, pattern=r"^\d+$")
            if v:
                out.append(Claim(f"pavement.mcw.{layer}_mm", int(v[0][0]), "PAV", v[0][1].page,
                                 "Crust composition (IRC:37-2018)", raw=v[0][0], unit="mm"))
    return out


def _project_ends(c: Corpus):
    for ln in c.lines("SCH-A"):
        m = re.search(r"(\d+\.\d+)°\s*N\s*(\d+\.\d+)°\s*E\s*and\s*(\d+\.\d+)°\s*N\s*(\d+\.\d+)°\s*E", ln.text)
        if m:
            a = Claim("coord.start", f"{m.group(1)} N {m.group(2)} E", "SCH-A", ln.page, "Annex-I B. Alignment",
                      raw=m.group(1))
            b = Claim("coord.end", f"{m.group(3)} N {m.group(4)} E", "SCH-A", ln.page, "Annex-I B. Alignment",
                      raw=m.group(3))
            return {"start": (float(m.group(1)), float(m.group(2)), a.value, a),
                    "end": (float(m.group(3)), float(m.group(4)), b.value, b)}
    return None


def _project_facts(c: Corpus, sa_t: dict, markers: list[dict]) -> dict:
    """Project name, lane count and chainage limits, read from the package itself
    (cover page, Schedule A lane table, KMZ), so nothing is tied to one road."""
    head = c.lines("DPR")[:400]
    cover = " ".join(x.text for x in head[:6])
    lanes = re.search(r"to\s*(\d)\s*-?\s*Lan", cover, re.I)
    rng = next(((x, m) for x in head
                if (m := re.search(r"(\d{1,3}\+\d{3})\s*(?:to|–|-)\s*(?:km\.?\s*)?(\d{1,3}\+\d{3})", x.text, re.I))),
               None)
    lc = sa_t.get("lane_config", [])
    lim_exist = (min(r["frm"] for r in lc), max(r["to"] for r in lc)) if lc else None
    if markers:
        lim_design = (markers[0]["chainage"], markers[-1]["chainage"])
    elif rng:
        lim_design = (ch.parse(rng[1].group(1)), ch.parse(rng[1].group(2)))
    else:
        lim_design = None
    sec = re.search(r"Lane of\s+(.+?Section of NH-?\w+)", cover) or re.search(r"of\s+(.+?Section of NH-?\w+)", cover)
    return dict(name=(sec.group(1) if sec else c.title("DPR")) + (f" ({lanes.group(1)}-laning)" if lanes else ""),
                lanes=int(lanes.group(1)) if lanes else 0,
                lim_exist=lim_exist or lim_design, lim_design=lim_design or lim_exist,
                title_range=rng)


def _normalise(claims: list[Claim]) -> list[Claim]:
    """Put claims that count the same thing on the same basis under one key."""
    for c in claims:
        if c.key == "count.pipe_culvert.existing":
            if c.doc == "DPR" or "includes canal syphons" in c.note:
                c.key = "count.pipe_culvert_incl_syphon.existing"
                c.note = (c.note + "; " if c.note else "") + "normalised: count includes canal syphons"
    return claims


def _attach_chainage(f: Finding):
    if f.chainage_from is not None:
        return
    for e in f.evidence:
        if e.note.startswith("count of listed rows"):
            continue   # the last row of a counted list is not the location of the issue
        if e.chainage_from is not None:
            f.chainage_from, f.chainage_to = e.chainage_from, e.chainage_to
            return
        v = ch.parse(e.raw) if e.raw and ch.is_chainage(e.raw) else None
        if v:
            f.chainage_from = f.chainage_to = v
            return


def chainage_transform(sb_t: dict, exist_lim, design_lim) -> list[tuple[float, float]]:
    """Control points (existing, design) learned from the project limits and the
    realignment / bypass tables of Schedule B. Between control points the map is
    linear. Lets Schedule A (existing chainage) and Schedule B / DPR (design
    chainage) findings be placed on one corridor."""
    pts = [(exist_lim[0], design_lim[0]), (exist_lim[1], design_lim[1])]
    for r in sb_t.get("realignment", []) + sb_t.get("bypass", []):
        pts += [(r["ex_from"], r["d_from"]), (r["ex_to"], r["d_to"])]
    pts = sorted(set(pts))
    return [p for i, p in enumerate(pts) if i == 0 or p[1] > pts[i - 1][1]]


def to_design(x: float, pts) -> float:
    if x <= pts[0][0]:
        return pts[0][1] + (x - pts[0][0])
    for (a, b), (c_, d) in zip(pts, pts[1:]):
        if a <= x <= c_:
            return b + (x - a) * (d - b) / (c_ - a) if c_ != a else b
    return pts[-1][1] + (x - pts[-1][0])


def run(data_dir: str | Path, out_dir: str | Path | None = None, verbose: bool = True,
        corpus: Corpus | None = None) -> dict:
    t0 = time.time()
    c = corpus or Corpus(data_dir)
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    log(f"[1/4] Documents found: {', '.join(sorted(c.paths))}")

    claims: list[Claim] = []
    dpr, dpr_t = X.dpr_claims(c)
    sa, sa_t = X.schedule_a(c)
    sb, sb_t = X.schedule_b(c)
    claims += dpr + sa + sb + X.pavement_dpr(c) + _pavement_report(c)
    # DPR structure-summary columns -> 'new' / 'reconstruction' claims to compare with Schedule B lists
    for feat, (v, cells) in dpr_t.get("dpr_structure_summary", {}).items():
        if feat in ("major_bridge", "minor_bridge", "box_culvert"):
            claims.append(Claim(f"count.{feat}.new", v[3], "DPR", cells[3].page,
                                "Structure summary (New construction column)", raw=cells[3].text))
        if feat == "box_culvert":
            claims.append(Claim("count.culvert.reconstruction", v[2], "DPR", cells[2].page,
                                "Structure summary (Reconstruction column, culverts)", raw=cells[2].text))
    code_refs = X.code_references(c)
    hcr, vcr = D.horizontal_curves(c), D.vertical_curves(c)
    markers = D.kmz_markers(c)
    xerr = D.excel_error_cells(c)
    recaps = [D.recap(c, s) for s in ("RECAP (HAM)", "RECAP (EPC)")]
    cbr = D.cost_bridges(c)
    claims = _normalise(claims)
    log(f"[2/4] Extracted {len(claims)} claims, {len(code_refs)} code references, {len(hcr)} horizontal & "
        f"{len(vcr)} vertical curve elements, {len(markers)} GIS chainage markers, {len(cbr)} priced bridges")

    ctx = R.Ctx()
    P = _project_facts(c, sa_t, markers)
    lim_exist, lim_design = P["lim_exist"], P["lim_design"]
    # --- GIS first: it adds the KMZ design length as a claim
    R.kmz_alignment(ctx, markers, claims, D.haversine, _project_ends(c))
    # --- cross-document
    R.cross_document_counts(ctx, claims)
    R.cross_document_values(ctx, claims, "length.design_km", "Design length of project highway", 0.005, "km",
                            "Minor", "One design length must be used across DPR, schedules, alignment and estimate.")
    R.cross_document_values(ctx, claims, "length.existing_km", "Existing length", 0.005, "km")
    R.cross_document_values(ctx, claims, "length.bypass_km", "Bypass length", 0.005, "km")
    R.cross_document_values(ctx, claims, "length.realignment_km", "Realignment length", 0.005, "km")
    R.cross_document_values(ctx, claims, "pavement.", "Pavement layer thickness", 0, "mm", "Major",
                            "IRC:37-2018 pavement design must be carried consistently into DPR and Schedule B.")
    multi_doc = {cl.key for cl in claims if len({x.doc for x in claims if x.key == cl.key}) > 1}
    R.declared_vs_listed(ctx, [cl for cl in claims if cl.key not in multi_doc])
    R.structure_summary_arithmetic(ctx, dpr_t.get("dpr_structure_summary", {}))
    # realignment + bypass total
    tot = next((x for x in claims if x.key == "length.realign_plus_bypass_km"), None)
    if tot:
        parts = [x for x in claims if x.key in ("length.realignment_km", "length.bypass_km") and x.doc == "DPR"]
        if abs(sum(p.value for p in parts) - tot.value) > 0.01:
            ctx.add(Finding("INT-SUM", "Total realignment + bypass length ≠ sum of parts", "Minor",
                            "Internal consistency", f"{tot.value} km vs {sum(p.value for p in parts)} km",
                            evidence=[tot] + parts, action="Correct the total."))
        else:
            ctx.ok("INT")
    # --- chainage tables (Schedule A, existing chainage)
    R.chainage_table(ctx, sa_t["land"], "SCH-A", "Sec. 2 Land", length=lambda r: num(r.cells[0]) if r.cells else None,
                     length_raw=lambda r: r.cells[0] if r.cells else None, limits=lim_exist)
    R.chainage_table(ctx, sa_t["row"], "SCH-A", "Annex-II Right of Way",
                     length=lambda r: num(r.cells[0]) if r.cells else None,
                     length_raw=lambda r: r.cells[0] if r.cells else None, limits=lim_exist)
    R.chainage_table(ctx, sa_t["carriageway"], "SCH-A", "Sec. 3 Carriageway",
                     length=lambda r: num(r.cells[0]) if r.cells else None,
                     length_raw=lambda r: r.cells[0] if r.cells else None, limits=lim_exist)
    R.chainage_table(ctx, sa_t["builtup"], "SCH-A", "Sec. 2A Built-up sections", contiguous=False)
    R.chainage_table(ctx, sa_t["lane_config"], "SCH-A", "Annex-I Lane configuration",
                     page_of=lambda r: r["page"], frm=lambda r: r["frm"], to=lambda r: r["to"],
                     length=lambda r: r["length_km"], length_unit_m=1000.0,
                     raw_from=lambda r: r["raw_from"], raw_to=lambda r: r["raw_to"],
                     length_raw=lambda r: f"{r['length_km']:.3f}", limits=lim_exist)
    R.point_list(ctx, sa_t["junctions"], "SCH-A", "Sec. C Junctions", lim_exist)
    R.point_list(ctx, sa_t["minor_bridges"], "SCH-A", "Sec. 8 Minor Bridges", lim_exist)
    R.point_list(ctx, sa_t["culverts"], "SCH-A", "Sec. 9 Culverts", lim_exist)
    for k, rows in sb_t.items():
        if k.startswith("list_") and rows:
            R.point_list(ctx, rows, "SCH-B", k.replace("list_", "Sch-B list: "), lim_design)
    for k in ("dpr_list_vup", "dpr_list_lvup", "dpr_list_pup"):
        R.point_list(ctx, dpr_t.get(k, []), "DPR", k.replace("dpr_list_", "DPR list: ").upper(), lim_design)
    for b in sb_t.get("bypass", []) + sb_t.get("realignment", []):
        if abs((b["d_to"] - b["d_from"]) / 1000 - b["length_km"]) > 0.005:
            ctx.add(Finding("CHN-LEN", f"{b['name']}: design length {b['length_km']} km ≠ design chainage span",
                            "Minor", "Chainage integrity",
                            f"{b['raws'][2]}–{b['raws'][3]} = {(b['d_to'] - b['d_from']) / 1000:.3f} km",
                            evidence=[Claim("len", b["length_km"], "SCH-B", b["page"], "", raw=b["raws"][4])]))
        else:
            ctx.ok("CHN")
    R.lane_config_vs_carriageway(ctx, sa_t["lane_config"], sa_t["carriageway"],
                                 next((x for x in claims if x.key == "length.existing_4lane_m"), None))
    # --- standards
    R.standards_references(ctx, code_refs, lanes=P["lanes"])
    # --- geometry
    R.horizontal_geometry(ctx, hcr)
    R.vertical_geometry(ctx, vcr)
    # --- cost
    R.excel_errors(ctx, xerr)
    for rc in recaps:
        R.recap_checks(ctx, rc)
    R.bridges_cost_vs_schedule(ctx, cbr, {
        "Sch-B 7.3.2 A (New Major Bridges)": sb_t.get("list_major_bridge.new", []),
        "Sch-B 7.3.2 B (New Minor Bridges)": sb_t.get("list_minor_bridge.new", []),
        "Sch-B 7.3.1 (Reconstruct/Widen)": sb_t.get("list_bridge.reconstruct_or_widen", []),
    })
    # end chainage stated in titles vs alignment
    if P["title_range"] and markers:
        ln, m = P["title_range"]
        t_from, t_to = m.group(1), m.group(2)
        gap = ch.parse(t_to) - markers[-1]["chainage"]
        if abs(gap) > 0.5:
            ctx.add(Finding("XDC-END", f"Project end chainage written as {t_to} in titles but alignment ends at {markers[-1]['name']}",
                            "Advisory", "Cross-document consistency",
                            f"Document titles give 'Design Ch. {t_from} to {t_to}'; the KMZ alignment ends at "
                            f"{markers[-1]['name']}. Difference {gap:.0f} m.",
                            evidence=[Claim("title", t_to, "DPR", ln.page, "Document title", raw=t_to),
                                      Claim("kmz", markers[-1]["name"], "KMZ", None, f"Placemark {markers[-1]['name']}")],
                            action="Use one end chainage consistently (rounding should be stated)."))
        else:
            ctx.ok("XDC")

    for f in ctx.findings:
        _attach_chainage(f)
    order = {s: i for i, s in enumerate(SEVERITIES)}
    ctx.findings.sort(key=lambda f: (order[f.severity], f.category, f.chainage_from or 0))

    tmap = chainage_transform(sb_t, lim_exist, lim_design)
    fdicts = []
    for f in ctx.findings:
        d = f.to_dict()
        docs = {e.doc for e in f.evidence}
        d["basis"] = "existing" if docs and docs <= {"SCH-A"} else "design"
        if f.chainage_from is not None:
            d["design_ch"] = to_design(f.chainage_from, tmap) if d["basis"] == "existing" else f.chainage_from
            if markers:
                m = min(markers, key=lambda mk: abs(mk["chainage"] - d["design_ch"]))
                d["lat"], d["lon"] = m["lat"], m["lon"]
        fdicts.append(d)

    result = dict(
        project=P["name"],
        generated=time.strftime("%Y-%m-%d %H:%M"),
        runtime_s=round(time.time() - t0, 1),
        documents={k: dict(file=c.filename(k), title=c.title(k)) for k in sorted(c.paths)},
        stats=dict(claims=len(claims), code_refs=len(code_refs), hcr=len(hcr), vcr=len(vcr), kmz_markers=len(markers),
                   excel_error_cells=len(xerr), cost_bridges=len(cbr),
                   findings=len(ctx.findings), by_severity=dict(Counter(f.severity for f in ctx.findings)),
                   checks=dict(ctx.checked), passed=dict(ctx.passed)),
        findings=fdicts,
        claims=[cl.to_dict() for cl in claims],
        corridor=dict(design=lim_design, existing=lim_exist, chainage_map=tmap,
                      spans=[(r["d_from"], r["d_to"], f"Realignment {r['raws'][2]}–{r['raws'][3]}")
                             for r in sb_t.get("realignment", [])] +
                            [(r["d_from"], r["d_to"], f"{r['name']} bypass") for r in sb_t.get("bypass", [])],
                      markers=[dict(n=m["name"], c=m["chainage"], lat=m["lat"], lon=m["lon"]) for m in markers[::5]]),
    )
    log(f"[3/4] {len(ctx.findings)} findings: {result['stats']['by_severity']}; "
        f"{sum(ctx.checked.values())} checks run, {sum(ctx.passed.values())} passed")
    if out_dir:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "findings.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
        from .report import write_excel, write_html
        write_excel(result, out / "Review_Observations.xlsx")
        write_html(result, out / "Review_Observations.html")
        log(f"[4/4] Wrote {out / 'findings.json'}, Review_Observations.xlsx, Review_Observations.html "
            f"in {result['runtime_s']} s")
    return result


if __name__ == "__main__":
    data = sys.argv[1] if len(sys.argv) > 1 else "data"
    out = sys.argv[2] if len(sys.argv) > 2 else "output"
    run(data, out)

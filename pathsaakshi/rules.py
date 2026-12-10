"""Validation rules.

Every rule is deterministic, so the same input always gives the same findings.
Every finding cites the Claims it relies on. Each rule also records how many
checks *passed*, so the officer sees coverage ("what was verified"), not only
what failed.

Rule families
  XDC  cross-document consistency of the same parameter
  INT  internal consistency of one table (sum of parts = stated total)
  CHN  chainage table integrity (ordering, continuity, length arithmetic, limits)
  STD  standards / code references applicable to the project type
  GEO  geometric design (curves) against IRC design relations
  GIS  geospatial verification of chainages against the KMZ alignment
  CST  cost-estimate arithmetic and cross-check with technical schedules
"""
from __future__ import annotations

import re
import statistics
from collections import defaultdict

from . import chainage as ch
from .model import Claim, Finding

FEATURE_NAMES = {
    "major_bridge": "Major Bridges", "minor_bridge": "Minor Bridges", "box_culvert": "Box Culverts",
    "pipe_culvert": "Pipe Culverts", "pipe_culvert_incl_syphon": "Pipe Culverts (incl. canal syphons)",
    "vup": "Vehicular Underpasses (VUP)", "lvup": "Light Vehicular Underpasses (LVUP)",
    "pup": "Pedestrian/Cattle Underpasses (PUP)", "flyover": "Flyovers", "fob": "Foot Over Bridges",
    "toll_plaza": "Toll Plazas", "curve_improvement": "Curve improvements", "realignment": "Realignments",
    "bypass": "Bypasses", "truck_layby": "Truck lay-byes", "canal_syphon": "Canal syphons",
    "culvert": "Culverts", "bridge": "Bridges",
}


class Ctx:
    def __init__(self):
        self.findings: list[Finding] = []
        self.passed: dict[str, int] = defaultdict(int)
        self.checked: dict[str, int] = defaultdict(int)

    def ok(self, family: str, n: int = 1):
        self.passed[family] += n
        self.checked[family] += n

    def add(self, f: Finding):
        fam = f.rule_id.split("-")[0]
        self.checked[fam] += 1
        f.id = f"{f.rule_id}-{sum(1 for x in self.findings if x.rule_id == f.rule_id) + 1:02d}"
        self.findings.append(f)


def _fmt_val(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


# =========================================================================== XDC
def cross_document_counts(ctx: Ctx, claims: list[Claim]):
    groups: dict[str, list[Claim]] = defaultdict(list)
    for c in claims:
        if c.key.startswith("count."):
            groups[c.key].append(c)
    for key, cs in sorted(groups.items()):
        if len(cs) < 2:
            continue
        values = sorted({c.value for c in cs})
        _, feat, phase = key.split(".")
        name = FEATURE_NAMES.get(feat, feat)
        if len(values) == 1:
            ctx.ok("XDC", len(cs) - 1)
            continue
        docs = sorted({c.doc for c in cs})
        where = f"within {docs[0]}" if len(docs) == 1 else f"across {', '.join(docs)}"
        by_val = defaultdict(list)
        for c in cs:
            by_val[c.value].append(c.cite())
        detail = "; ".join(f"{_fmt_val(v)} per {', '.join(src)}" for v, src in sorted(by_val.items()))
        contract = any(c.doc.startswith("SCH") for c in cs)
        sev = "Major" if phase in ("proposed", "new", "reconstruction") or contract else "Minor"
        basis = ""
        if any("Retain/Widen" in c.locator for c in cs) or any("incl" in c.raw.lower() for c in cs):
            basis = (" Some sources may count on a different basis (e.g. total including retained "
                     "structures vs. new only); the basis must then be stated explicitly and used consistently.")
        ctx.add(Finding(
            rule_id="XDC-CNT", severity=sev, category="Cross-document consistency",
            title=f"{name} ({phase}): {len(values)} different counts {where} "
                  f"({' / '.join(_fmt_val(v) for v in values)})",
            description=f"The number of {name.lower()} ({phase}) is stated differently: {detail}.{basis}",
            evidence=cs, requirement="Quantities of the same item must agree across the DPR report, technical "
                                     "schedules and estimate (NHAI DPR appraisal: completeness & consistency check).",
            action=f"Reconcile the count of {name.lower()} ({phase}) against the structure-wise list, correct "
                   f"all summary tables and the BOQ, and state the counting basis.",
            confidence=0.95 if not basis else 0.8))


def cross_document_values(ctx: Ctx, claims: list[Claim], key_prefix: str, title: str, tol: float,
                          unit: str, severity: str = "Minor", requirement: str = ""):
    groups: dict[str, list[Claim]] = defaultdict(list)
    for c in claims:
        if c.key.startswith(key_prefix):
            groups[c.key].append(c)
    for key, cs in groups.items():
        if len(cs) < 2:
            continue
        vals = [float(c.value) for c in cs]
        if max(vals) - min(vals) <= tol:
            ctx.ok("XDC", len(cs) - 1)
            continue
        detail = "; ".join(f"{_fmt_val(c.value)} {unit} per {c.cite()}" for c in cs)
        ctx.add(Finding(rule_id="XDC-VAL", severity=severity, category="Cross-document consistency",
                        title=f"{title}: inconsistent values ({key.split('.')[-1]})",
                        description=f"{title} differs between documents beyond tolerance ±{tol} {unit}: {detail}.",
                        evidence=cs, requirement=requirement or "Same parameter must have one value across the DPR package.",
                        action="Confirm the correct value and correct the other documents."))


# =========================================================================== INT
def structure_summary_arithmetic(ctx: Ctx, rows: dict, doc="DPR"):
    for feat, (v, cells) in rows.items():
        parts, total = v[:4], v[4]
        if sum(parts) == total:
            ctx.ok("INT")
            continue
        ev = [Claim(f"summary.{feat}.{lab}", v[i], doc, cells[i].page, "Structure summary table", raw=cells[i].text)
              for i, lab in enumerate(["retain", "widen", "reconstruct", "new", "total"])]
        ctx.add(Finding(rule_id="INT-SUM", severity="Major", category="Internal consistency",
                        title=f"{FEATURE_NAMES.get(feat, feat)}: row total does not equal sum of parts",
                        description=f"Retain {v[0]} + Widen {v[1]} + Reconstruct {v[2]} + New {v[3]} = {sum(parts)}, "
                                    f"but Total is stated as {total}.",
                        evidence=ev, requirement="Arithmetic correctness of summary tables.",
                        action="Correct the row total or the component counts."))


def declared_vs_listed(ctx: Ctx, claims: list[Claim]):
    """A schedule's own 'total number' statement vs the rows it lists."""
    by_key = defaultdict(list)
    for c in claims:
        by_key[(c.doc, c.key)].append(c)
    for (doc, key), cs in by_key.items():
        declared = [c for c in cs if "rows counted" not in c.locator and c.note != "count of listed rows"]
        listed = [c for c in cs if c.note.startswith("count of listed rows")]
        for d in declared:
            for l in listed:
                if d.value == l.value:
                    ctx.ok("INT")
                    continue
                feat = key.split(".")[1]
                ctx.add(Finding(
                    rule_id="INT-LST", severity="Major" if doc.startswith("SCH") else "Minor",
                    category="Internal consistency",
                    title=f"{doc}: declared number of {FEATURE_NAMES.get(feat, feat).lower()} ({d.value}) "
                          f"≠ rows listed ({l.value})",
                    description=f"{d.cite()} declares {d.value}, but the structure-wise list in {l.cite()} "
                                f"contains {l.value} entries.",
                    evidence=[d, l], requirement="A schedule's totals must match its own itemised lists "
                                                 "(Schedule A is part of the Concession Agreement).",
                    action="Verify each listed structure on the inventory and correct either the list or the total."))


# =========================================================================== CHN
def chainage_table(ctx: Ctx, rows, doc: str, name: str, page_of=lambda r: r.page,
                   frm=lambda r: r.chainages[0], to=lambda r: r.chainages[1],
                   length=lambda r: None, length_unit_m: float = 1.0, contiguous: bool = True,
                   raw_from=lambda r: r.raw_chainages[0], raw_to=lambda r: r.raw_chainages[1],
                   limits: tuple[float, float] | None = None, length_raw=lambda r: None):
    for i, r in enumerate(rows):
        f, t = frm(r), to(r)
        if t <= f:
            ctx.add(Finding(rule_id="CHN-ORD", severity="Minor", category="Chainage integrity",
                            title=f"{name}: 'To' chainage not after 'From' ({raw_from(r)} → {raw_to(r)})",
                            description=f"Row {i + 1} of {name} runs from {raw_from(r)} to {raw_to(r)}.",
                            evidence=[Claim("row", raw_to(r), doc, page_of(r), name, raw=raw_to(r))],
                            action="Correct the chainage range.", chainage_from=f, chainage_to=t))
        L = length(r)
        if L is not None:
            Lm = L * length_unit_m
            if abs((t - f) - Lm) > 1.0:
                ctx.add(Finding(rule_id="CHN-LEN", severity="Minor", category="Chainage integrity",
                                title=f"{name}: length {_fmt_val(L)} ≠ To − From ({(t - f) / length_unit_m:g}) at {raw_from(r)}",
                                description=f"Row {i + 1}: {raw_from(r)} to {raw_to(r)} spans {t - f:.0f} m but the "
                                            f"stated length is {Lm:.0f} m (difference {abs(t - f - Lm):.0f} m).",
                                evidence=[Claim("row.length", L, doc, page_of(r), name, raw=length_raw(r) or raw_to(r)),
                                          Claim("row.from", raw_from(r), doc, page_of(r), name, raw=raw_from(r))],
                                action="Recompute the length from the chainages.", chainage_from=f, chainage_to=t))
            else:
                ctx.ok("CHN")
        if contiguous and i + 1 < len(rows):
            nf = frm(rows[i + 1])
            if abs(nf - t) > 0.5:
                kind = "gap" if nf > t else "overlap"
                ctx.add(Finding(rule_id="CHN-CONT", severity="Minor", category="Chainage integrity",
                                title=f"{name}: {kind} of {abs(nf - t):.0f} m between {raw_to(r)} and {raw_from(rows[i + 1])}",
                                description=f"Row {i + 1} ends at {raw_to(r)} but row {i + 2} starts at "
                                            f"{raw_from(rows[i + 1])}: a {kind} in a table that should cover the "
                                            f"corridor continuously.",
                                evidence=[Claim("row.to", raw_to(r), doc, page_of(r), name, raw=raw_to(r)),
                                          Claim("row.from", raw_from(rows[i + 1]), doc, page_of(rows[i + 1]), name,
                                                raw=raw_from(rows[i + 1]))],
                                action="Fill the gap / remove the overlap so the table covers the whole stretch once.",
                                chainage_from=min(t, nf), chainage_to=max(t, nf)))
            else:
                ctx.ok("CHN")
    if limits and rows and contiguous:
        a, b = frm(rows[0]), to(rows[-1])
        if abs(a - limits[0]) > 1 or abs(b - limits[1]) > 1:
            ctx.add(Finding(rule_id="CHN-LIM", severity="Minor", category="Chainage integrity",
                            title=f"{name}: covers {ch.fmt(a)}–{ch.fmt(b)}, project limits are {ch.fmt(limits[0])}–{ch.fmt(limits[1])}",
                            description="The table does not span exactly the project limits.",
                            evidence=[Claim("row.from", raw_from(rows[0]), doc, page_of(rows[0]), name, raw=raw_from(rows[0])),
                                      Claim("row.to", raw_to(rows[-1]), doc, page_of(rows[-1]), name, raw=raw_to(rows[-1]))],
                            action="Extend/trim the table to the project limits."))
        else:
            ctx.ok("CHN")


def point_list(ctx: Ctx, rows, doc: str, name: str, limits: tuple[float, float] | None = None):
    """Locations listed in increasing chainage order and inside project limits."""
    for i, r in enumerate(rows):
        c = r.chainages[0]
        restart = r.serial == 1 and i > 0          # a new sub-table in the same section
        if i > 0 and not restart and c < rows[i - 1].chainages[0]:
            p = rows[i - 1]
            ctx.add(Finding(rule_id="CHN-SEQ", severity="Minor", category="Chainage integrity",
                            title=f"{name}: Sr. {r.serial} at {r.raw_chainages[0]} is out of sequence "
                                  f"(after {p.raw_chainages[0]})",
                            description=f"Entries are listed in increasing chainage, but Sr. {r.serial} "
                                        f"({r.raw_chainages[0]}) follows Sr. {p.serial} ({p.raw_chainages[0]}). "
                                        f"This is either a typing error in the chainage or a mis-ordered entry.",
                            evidence=[Claim("row", r.raw_chainages[0], doc, r.page, name, raw=r.raw_chainages[0]),
                                      Claim("row", p.raw_chainages[0], doc, p.page, name, raw=p.raw_chainages[0])],
                            action="Verify the chainage of this entry against the strip plan / site inventory.",
                            chainage_from=c, chainage_to=c))
        else:
            ctx.ok("CHN")
        if limits and not (limits[0] - 1 <= c <= limits[1] + 1):
            ctx.add(Finding(rule_id="CHN-OUT", severity="Minor", category="Chainage integrity",
                            title=f"{name}: Sr. {r.serial} at {r.raw_chainages[0]} lies outside project limits "
                                  f"{ch.fmt(limits[0])}–{ch.fmt(limits[1])}",
                            description="A listed item is located outside the stated project stretch.",
                            evidence=[Claim("row", r.raw_chainages[0], doc, r.page, name, raw=r.raw_chainages[0])],
                            action="Confirm whether the item belongs to this project and correct the chainage.",
                            chainage_from=c, chainage_to=c))


# =========================================================================== GEO
def horizontal_geometry(ctx: Ctx, elems: list[dict], e_max=0.07, f=0.15, declared_min_speed=80):
    """Independent recomputation of the minimum radius R = V^2 / (127 (e + f)) (IRC relation)."""
    for i, el in enumerate(elems):
        V = el["speed"]
        if el["type"] == "Curve" and el["radius"] and V:
            rmin = V * V / (127 * (e_max + f))
            if el["radius"] + 0.5 < rmin:
                ctx.add(Finding(rule_id="GEO-RAD", severity="Critical", category="Technical validation",
                                title=f"Curve {el['number']} radius {el['radius']:.0f} m < minimum {rmin:.0f} m for {V:.0f} km/h",
                                description=f"Radius at {el['raw_start']} is below the minimum given by "
                                            f"R = V²/127(e+f) with e={e_max}, f={f}.",
                                evidence=[Claim("curve.radius", el["radius"], "CURVE", None, f"HCR Data!J{el['row']}",
                                                raw=str(el['radius']))],
                                requirement="IRC:SP:84-2019 horizontal alignment (R = V²/127(e+f), e ≤ 7 %, f = 0.15)",
                                action="Increase the radius or reduce/sign the design speed with justification.",
                                chainage_from=el["start"], chainage_to=el["end"]))
            else:
                ctx.ok("GEO")
            if el["min_radius"] and abs(el["min_radius"] - rmin) > 0.03 * rmin:
                ctx.add(Finding(rule_id="GEO-TAB", severity="Advisory", category="Technical validation",
                                title=f"Curve {el['number']}: software minimum radius {el['min_radius']:.0f} m differs from recomputed {rmin:.0f} m",
                                description="The design-software table value does not match the IRC relation.",
                                evidence=[Claim("curve.min_radius", el["min_radius"], "CURVE", None, f"HCR Data!K{el['row']}")],
                                requirement="IRC:SP:84-2019", action="Check the design-criteria file used in the software."))
        if el["type"].startswith("Spiral") and el["min_spiral"] and el["length"]:
            if el["length"] + 0.01 < el["min_spiral"]:
                ctx.add(Finding(rule_id="GEO-SPI", severity="Major", category="Technical validation",
                                title=f"Element {el['no']}: transition {el['length']:.1f} m < minimum {el['min_spiral']:.1f} m",
                                description="Transition (spiral) length below the minimum required.",
                                evidence=[Claim("spiral.length", el["length"], "CURVE", None, f"HCR Data!G{el['row']}")],
                                requirement="IRC:SP:84-2019 transition curves", action="Lengthen the transition."))
            else:
                ctx.ok("GEO")
        if V and V < declared_min_speed:
            ctx.add(Finding(rule_id="GEO-SPD", severity="Major", category="Technical validation",
                            title=f"Element {el['no']} designed for {V:.0f} km/h < declared minimum {declared_min_speed} km/h",
                            description="Design speed lower than that declared in the DPR.",
                            evidence=[Claim("speed", V, "CURVE", None, f"HCR Data!M{el['row']}")],
                            requirement="DPR Table 6-2 design speed", action="Justify or redesign."))
        if i + 1 < len(elems) and el["end"] and elems[i + 1]["start"]:
            gap = elems[i + 1]["start"] - el["end"]
            if abs(gap) > 0.05:
                ctx.add(Finding(rule_id="GEO-CONT", severity="Major", category="Technical validation",
                                title=f"Alignment discontinuity of {gap:.2f} m after element {el['no']}",
                                description=f"Element ends at {el['raw_end']} but next starts at {elems[i + 1]['raw_start']}.",
                                evidence=[Claim("station", el["raw_end"], "CURVE", None, f"HCR Data!Q{el['row']}")],
                                action="Fix the station equation / alignment chainage."))
            else:
                ctx.ok("GEO")


def vertical_geometry(ctx: Ctx, vcs: list[dict]):
    for v in vcs:
        need = v["k_ssd"] if "crest" in v["kind"].lower() else v["k_hsd"]
        if v["k"] is None or need is None:
            continue
        if v["k"] + 1e-6 < need:
            ctx.add(Finding(rule_id="GEO-VK", severity="Major", category="Technical validation",
                            title=f"Vertical curve at {v['raw_pvi']}: K={v['k']:.1f} < required {need:.1f}",
                            description=f"{v['kind']} curve K-value below the minimum for {v['speed']:.0f} km/h.",
                            evidence=[Claim("vc.k", v["k"], "CURVE", None, f"VCR DATA!J{v['row']}")],
                            requirement="IRC:SP:23 vertical curves", action="Lengthen the vertical curve.",
                            chainage_from=v["pvi"], chainage_to=v["pvi"]))
        else:
            ctx.ok("GEO")


# =========================================================================== GIS
def kmz_alignment(ctx: Ctx, markers: list[dict], claims: list[Claim], haversine, stated_ends=None):
    """KMZ chainage markers are label anchors (offset a few metres from the centreline), so single
    100 m intervals are noisy. We therefore test (1) total path length vs chainage span,
    (2) missing markers, (3) gross mislabels (> 40 % off), (4) project end points."""
    if len(markers) < 2:
        return
    steps = [b["chainage"] - a["chainage"] for a, b in zip(markers, markers[1:])]
    nominal = statistics.mode(steps)
    path = sum(haversine(a["lat"], a["lon"], b["lat"], b["lon"]) for a, b in zip(markers, markers[1:]))
    span = markers[-1]["chainage"] - markers[0]["chainage"]
    if abs(path - span) > 0.005 * span:
        ctx.add(Finding(rule_id="GIS-LEN", severity="Major", category="Geospatial verification",
                        title=f"Alignment length on ground {path / 1000:.3f} km ≠ chainage span {span / 1000:.3f} km",
                        description="The KMZ alignment does not match its own chainage.",
                        evidence=[Claim("kmz", markers[-1]["name"], "KMZ", None, "All markers")],
                        action="Re-chain the alignment."))
    else:
        ctx.ok("GIS")
    bad = []
    for a, b in zip(markers, markers[1:]):
        d = haversine(a["lat"], a["lon"], b["lat"], b["lon"])
        dc = b["chainage"] - a["chainage"]
        if dc > nominal * 1.5:
            bad.append((a, b, d, dc, "missing"))
        elif abs(d - dc) > 0.4 * dc:
            bad.append((a, b, d, dc, "gross"))
        else:
            ctx.ok("GIS")
    for a, b, d, dc, kind in bad[:25]:
        ctx.add(Finding(rule_id="GIS-SPC", severity="Minor", category="Geospatial verification",
                        title=(f"KMZ: chainage markers missing between {a['name']} and {b['name']}" if kind == "missing"
                               else f"KMZ markers {a['name']}→{b['name']}: {d:.0f} m on ground vs {dc:.0f} m by chainage"),
                        description="Chainage markers are missing or mislabelled at this location; the alignment "
                                    "chainage cannot be verified here.",
                        evidence=[Claim("kmz.marker", a["name"], "KMZ", None, f"Placemark {a['name']}",
                                        raw=f"{a['lat']:.6f}, {a['lon']:.6f}"),
                                  Claim("kmz.marker", b["name"], "KMZ", None, f"Placemark {b['name']}",
                                        raw=f"{b['lat']:.6f}, {b['lon']:.6f}")],
                        action="Check the alignment chainage at this location.",
                        chainage_from=a["chainage"], chainage_to=b["chainage"]))
    # design length from KMZ vs documents
    kmz_len = (markers[-1]["chainage"] - markers[0]["chainage"]) / 1000
    kc = Claim("length.design_km", round(kmz_len, 3), "KMZ", None,
               f"Markers {markers[0]['name']} to {markers[-1]['name']}", raw=f"{kmz_len:.3f} km")
    claims.append(kc)
    if stated_ends:
        for label, (lat, lon, raw, src) in stated_ends.items():
            m = markers[0] if label == "start" else markers[-1]
            d = haversine(lat, lon, m["lat"], m["lon"])
            if d > 150:
                ctx.add(Finding(rule_id="GIS-END", severity="Minor", category="Geospatial verification",
                                title=f"Stated project {label} point is {d:.0f} m from the alignment {label} ({m['name']})",
                                description=f"{src.cite()} gives the {label} as {raw}; the KMZ alignment {label} "
                                            f"marker {m['name']} is at {m['lat']:.6f}, {m['lon']:.6f}.",
                                evidence=[src, Claim("kmz.marker", m["name"], "KMZ", None, f"Placemark {m['name']}",
                                                     raw=f"{m['lat']:.6f}, {m['lon']:.6f}")],
                                action="Correct the coordinates of the project limits."))
            else:
                ctx.ok("GIS")


# =========================================================================== CST
def excel_errors(ctx: Ctx, errors: list[dict]):
    """Grouped: one finding for quantity/abstract sheets (feed the BOQ), one for supporting sheets."""
    by_sheet = defaultdict(list)
    for e in errors:
        by_sheet[e["sheet"]].append(e)
    qty_re = re.compile(r"(?i)^(mes|abs|meas|summ|cd works|culvert|bridge|major bridge|minor bridge|recap|ch\.)")
    groups = {"Major": {s: es for s, es in by_sheet.items() if qty_re.match(s)},
              "Minor": {s: es for s, es in by_sheet.items() if not qty_re.match(s)}}
    for sev, sheets in groups.items():
        if not sheets:
            continue
        n = sum(len(v) for v in sheets.values())
        ranked = sorted(sheets.items(), key=lambda kv: -len(kv[1]))
        listing = "; ".join(f"'{s}' {len(es)}" for s, es in ranked)
        kind = "measurement/abstract sheets that feed the BOQ" if sev == "Major" else "supporting/reference sheets"
        evidence = [Claim("excel.error", es[0]["value"], "COST", None, f"{s}!{es[0]['cell']}", raw=es[0]["value"],
                          note=f"{len(es)} error cells in this sheet") for s, es in ranked]
        ctx.add(Finding(rule_id="CST-ERR", severity=sev, category="Cost estimate integrity",
                        title=f"{n} formula-error cells (#N/A, #VALUE! …) in {len(sheets)} {kind}",
                        description=f"Cells evaluating to Excel errors were found in: {listing}. Quantities or "
                                    f"amounts depending on these cells may be silently missing from the estimate.",
                        evidence=evidence, requirement="Estimate must be arithmetically complete and traceable.",
                        action="Repair the broken references/lookups and re-verify every total that depends on them.",
                        confidence=1.0))


def recap_checks(ctx: Ctx, rc: dict):
    if not rc or not rc.get("total"):
        return
    s = sum(i["amount"] for i in rc["items"])
    t = rc["total"]
    if abs(s - t["amount"]) > 1:
        ctx.add(Finding(rule_id="CST-SUM", severity="Critical", category="Cost estimate integrity",
                        title=f"{rc['sheet']}: sub-estimates sum to {s / 1e7:.2f} Cr but Total Civil Cost is {t['amount'] / 1e7:.2f} Cr",
                        description="The recapitulation total does not equal the sum of its sub-estimates.",
                        evidence=[Claim("cost.total", t["amount"], "COST", None, f"{rc['sheet']}!row {t['row']}",
                                        raw=f"{t['amount']:.0f}")],
                        requirement="Arithmetic correctness of the cost estimate.", action="Correct the total."))
    else:
        ctx.ok("CST")
    for i in rc["items"]:
        if i["crore"] is not None and abs(i["amount"] / 1e7 - i["crore"]) > 0.01:
            ctx.add(Finding(rule_id="CST-CR", severity="Minor", category="Cost estimate integrity",
                            title=f"{rc['sheet']} row {i['row']}: Rs. to Crore conversion mismatch",
                            description=f"{i['amount']:.0f} Rs. ≠ {i['crore']} Cr.",
                            evidence=[Claim("cost.item", i["amount"], "COST", None, f"{rc['sheet']}!row {i['row']}")],
                            action="Correct the conversion."))
        else:
            ctx.ok("CST")
    # percentage centages: does the amount match the stated base?
    lab = {k: v[-1]["amount"] for k, v in rc["labelled"].items() if v}
    candidates = {"(A) total civil incl. cess & utilities": lab.get("(A)"),
                  "Total Civil Cost (before cess/utilities)": t["amount"]}
    for p in rc["pct"]:
        if not p["pct"] or not p["amount"] or "p.a." in p["desc"].lower():
            continue   # per-annum rates depend on a duration the sheet does not state
        m = re.search(r"\(([A-E])\)", p["desc"])
        if not m or f"({m.group(1)})" not in lab:
            continue
        base = lab[f"({m.group(1)})"]
        factor = p["pct"] / 100
        if "70%" in p["desc"]:
            factor *= 0.70
        if "with gst" in p["desc"].lower():
            factor *= 1.18
        expected = base * factor
        if abs(expected - p["amount"]) <= max(1.0, 0.001 * expected):
            ctx.ok("CST")
            continue
        explain = ""
        for nm, b in candidates.items():
            if b and abs(b * factor - p["amount"]) <= 0.001 * b * factor:
                explain = f" The amount matches the same rate applied to the {nm} ({b / 1e7:.2f} Cr) instead."
        ctx.add(Finding(rule_id="CST-PCT", severity="Minor", category="Cost estimate integrity",
                        title=f"{rc['sheet']}: '{p['desc'][:60]}' not computed on the stated base",
                        description=f"Stated: {p['desc']}. Expected {expected / 1e7:.2f} Cr on base "
                                    f"({m.group(1)}) = {base / 1e7:.2f} Cr; estimate shows {p['amount'] / 1e7:.2f} Cr "
                                    f"(difference {(expected - p['amount']) / 1e7:+.2f} Cr).{explain}",
                        evidence=[Claim("cost.centage", p["amount"], "COST", None, f"{rc['sheet']}!row {p['row']}",
                                        raw=p["desc"])],
                        requirement="Centages must be applied on the base stated in the estimate.",
                        action="Align the formula with the stated base (or correct the description)."))


def bridges_cost_vs_schedule(ctx: Ctx, cost_rows: list[dict], sched: dict[str, list], tol_m: float = 30.0):
    """Match each bridge in the estimate to Schedule B by chainage; compare span arrangement and scope."""
    def spans_of(row):
        cells = row.cells
        txt = " ".join(cells[:6])
        m = re.search(r"(\d+)\s*x\s*(\d+(?:\.\d+)?)", txt)
        return (float(m.group(1)), float(m.group(2))) if m else None

    sched_items = []
    for scope, rows in sched.items():
        for r in rows:
            sched_items.append((scope, r))
    scope_conflicts = []
    for b in cost_rows:
        near = [(abs(r.chainages[0] - b["chainage"]), scope, r) for scope, r in sched_items
                if abs(r.chainages[0] - b["chainage"]) <= tol_m]
        if not near:
            continue
        _, scope, r = min(near, key=lambda x: x[0])
        sp = spans_of(r)
        if not sp:
            continue
        cost_len, sch_len = b["n_spans"] * b["span"], sp[0] * sp[1]
        ev = [Claim("cost.bridge", f"{b['n_spans']:g} x {b['span']:g}", "COST", None, f"Bridge!row {b['row']}",
                    raw=f"{b['chainage']:.0f}: {b['n_spans']:g} x {b['span']:g} m, {b['proposal']}"),
              Claim("sch.bridge", f"{sp[0]:g} x {sp[1]:g}", "SCH-B", r.page, scope, raw=r.raw_chainages[0])]
        if abs(cost_len - sch_len) > 0.02 * sch_len:
            ctx.add(Finding(rule_id="CST-SPAN", severity="Major", category="Cost vs technical schedule",
                            title=f"Bridge at {r.raw_chainages[0]}: estimate prices {b['n_spans']:g}×{b['span']:g} m "
                                  f"({cost_len:g} m) but Schedule B specifies {sp[0]:g}×{sp[1]:g} m ({sch_len:g} m)",
                            description=f"The cost estimate ('Bridge' sheet, ch. {b['chainage']:.0f}) and Schedule B "
                                        f"({scope}) describe different span arrangements for the same bridge. "
                                        f"Deck area and cost are therefore not based on the contracted structure.",
                            evidence=ev, requirement="Estimate quantities must follow the technical schedules / GAD.",
                            action="Adopt the GAD span arrangement in both documents and re-price the structure.",
                            chainage_from=r.chainages[0], chainage_to=r.chainages[0]))
        else:
            ctx.ok("CST")
        if "new" in scope.lower() and "recon" in str(b["proposal"]).lower():
            scope_conflicts.append((r, ev[0]))
        else:
            ctx.ok("CST")
    if scope_conflicts:
        chs = ", ".join(r.raw_chainages[0] for r, _ in scope_conflicts)
        ctx.add(Finding(rule_id="CST-SCOPE", severity="Minor", category="Cost vs technical schedule",
                        title=f"{len(scope_conflicts)} bridges are 'New construction' in Schedule B but priced as "
                              f"'Reconstruction' in the estimate",
                        description=f"Bridges at {chs} are listed under 7.3.2 Additional New Bridges in Schedule B, "
                                    f"while the estimate's 'Bridge' sheet labels them 'Reconstruction'. Dismantling "
                                    f"items and scope descriptions may therefore be wrong.",
                        evidence=[e for _, e in scope_conflicts], action="Align the proposal type in the estimate.",
                        chainage_from=scope_conflicts[0][0].chainages[0], chainage_to=scope_conflicts[-1][0].chainages[0]))
    # internal arithmetic of the bridge sheet + rate outliers
    for kind in ("minor_bridge", "major_bridge"):
        rows = [b for b in cost_rows if b["kind"] == kind]
        if len(rows) < 4:
            continue
        med = statistics.median(b["rate"] for b in rows)
        outliers = []
        for b in rows:
            if b["area"] and abs(b["amount"] / b["area"] - b["rate"]) > 0.01 * b["rate"] + 1:
                ctx.add(Finding(rule_id="CST-RATE", severity="Minor", category="Cost estimate integrity",
                                title=f"Bridge ch. {b['chainage']:.0f}: Amount/Area ≠ stated cost per sqm",
                                description=f"{b['amount']:.0f}/{b['area']} = {b['amount'] / b['area']:.0f} vs {b['rate']}.",
                                evidence=[Claim("cost.bridge", b["rate"], "COST", None, f"Bridge!row {b['row']}")],
                                action="Correct the rate column."))
            if b["rate"] > 1.5 * med:
                outliers.append(b)
            else:
                ctx.ok("CST")
        if outliers:
            lst = "; ".join(f"ch. {ch.fmt(b['chainage'])} {b['n_spans']:g}×{b['span']:g} m: Rs {b['rate']:,.0f}/sqm "
                            f"({b['rate'] / med:.1f}×)" for b in outliers)
            ctx.add(Finding(rule_id="CST-OUT", severity="Advisory", category="Cost estimate integrity",
                            title=f"{len(outliers)} {FEATURE_NAMES[kind].lower()} priced > 1.5× the median unit cost "
                                  f"(Rs {med:,.0f}/sqm)",
                            description=f"Unit-cost outliers among {len(rows)} {FEATURE_NAMES[kind].lower()} in the "
                                        f"estimate: {lst}. May be justified (longer single spans, foundations, skew), "
                                        f"but the justification should be on record.",
                            evidence=[Claim("cost.bridge", b["rate"], "COST", None, f"Bridge!row {b['row']}",
                                            raw=f"{b['chainage']:.0f}: Rs {b['rate']}/sqm") for b in outliers],
                            action="Record the reason for the higher unit cost or correct the estimate.",
                            chainage_from=outliers[0]["chainage"], chainage_to=outliers[-1]["chainage"], confidence=0.6))


# =========================================================================== STD
def standards_references(ctx: Ctx, claims: list[Claim], lanes: int):
    """A 4-lane project must be governed by IRC:SP:84 (4-laning manual), not IRC:SP:73 (2-laning)."""
    if lanes < 4:
        return
    sp73 = [c for c in claims if c.key == "code_ref.IRC:SP:73"]
    sp84 = [c for c in claims if c.key == "code_ref.IRC:SP:84"]
    governing = [c for c in sp73 if c.doc == "SCH-D"]
    others = [c for c in sp73 if c.doc != "SCH-D" and "&" not in c.note]
    if governing:
        ctx.add(Finding(rule_id="STD-MAN", severity="Critical", category="Standards compliance",
                        title="Schedule D adopts the two-lane manual IRC:SP:73 for a four-lane project",
                        description=f"{governing[0].cite()}: \"{governing[0].note[:140]}\". The project is upgradation "
                                    f"to four lanes and Schedule B and the DPR cite IRC:SP:84-2019 "
                                    f"({len(sp84)} references). Schedule D defines the governing 'Manual' for the "
                                    f"Concession, so this conflict affects the whole technical basis.",
                        evidence=governing[:1] + sp84[:2],
                        requirement="IRC:SP:84-2019 Manual of Specifications & Standards for Four Laning of Highways",
                        action="Replace the reference in Schedule D with IRC:SP:84-2019 and check all clauses "
                               "referring to 'the Manual'.", confidence=0.95))
    else:
        ctx.ok("STD")
    for c in others[:5]:
        ctx.add(Finding(rule_id="STD-REF", severity="Advisory", category="Standards compliance",
                        title=f"{c.doc} p.{c.page}: reference to two-lane manual IRC:SP:73",
                        description=f"\"{c.note[:160]}\"", evidence=[c],
                        requirement="IRC:SP:84-2019 for four-lane projects",
                        action="Confirm whether IRC:SP:84 was intended."))


def lane_config_vs_carriageway(ctx: Ctx, lane_rows: list[dict], cw_rows, text_claim: Claim | None, doc="SCH-A"):
    """Annex-I lane configuration vs Sec. 3 carriageway widths vs the prose statement."""
    four_len = 0.0
    for lr in lane_rows:
        # the carriageway row that covers this lane-configuration row (rows may be merged)
        cw = next((r for r in cw_rows if r.chainages[0] - 1 <= lr["frm"] and r.chainages[1] + 1 >= lr["to"]), None)
        is_four_cfg = "four" in lr["config"].lower()
        if cw is None:
            continue
        width = cw.cells[1] if len(cw.cells) > 1 else ""
        is_four_cw = "+" in width
        if is_four_cw:
            four_len += lr["to"] - lr["frm"]
        if is_four_cfg != is_four_cw:
            ctx.add(Finding(rule_id="XDC-LANE", severity="Minor", category="Cross-table consistency",
                            title=f"{lr['raw_from']}–{lr['raw_to']}: lane configuration '{lr['config']}' but "
                                  f"carriageway width '{width}'",
                            description=f"Annex-I lane-configuration table labels this stretch '{lr['config']}', while "
                                        f"the Sec. 3 carriageway table gives width '{width}' "
                                        f"({'dual' if is_four_cw else 'single'} carriageway).",
                            evidence=[Claim("lane.config", lr["config"], doc, lr["page"], "Annex-I lane configuration",
                                            raw=lr["raw_from"]),
                                      Claim("carriageway.width", width, doc, cw.page, "Sec. 3 Carriageway", raw=width)],
                            action="Correct the existing lane configuration (affects widening scheme & quantities).",
                            chainage_from=lr["frm"], chainage_to=lr["to"]))
        else:
            ctx.ok("XDC")
    if text_claim:
        if abs(text_claim.value - four_len) > 1:
            ctx.add(Finding(rule_id="XDC-LANE", severity="Minor", category="Cross-table consistency",
                            title=f"Existing four-lane length: text says {text_claim.value:.0f} m, carriageway table gives {four_len:.0f} m",
                            description="Prose and table disagree.", evidence=[text_claim], action="Correct."))
        else:
            ctx.ok("XDC")

"""Extract Claims from the PDF documents of the DPR package.

Each extractor returns a list of Claim objects. Claims are 'atomic facts with
provenance'; tables are also returned as row-lists for the table-integrity
rules (continuity, arithmetic, ordering).
"""
from __future__ import annotations

import re

from . import chainage as ch
from .corpus import Corpus, Line
from .model import Claim
from .textparse import rows_by_serial, find_label, values_after, num

# Canonical structure / feature names and the label patterns used for them.
FEATURES = {
    "major_bridge": r"major bridge",
    "minor_bridge": r"minor bridge",
    "box_culvert": r"box culvert",
    "pipe_culvert": r"pipe culvert",
    "vup": r"^(vup|vehicular underpass)\b",
    "lvup": r"^(lvup|light vehicular underpass)\b",
    "pup": r"^(pup|pedestrian( underpass|/cattle underpass)?|cattle underpass)\b",
    "flyover": r"^flyovers?\b",
    "fob": r"^foot over",
    "toll_plaza": r"^toll plaza",
    "curve_improvement": r"^curve improvements?",
    "realignment": r"^realignments?\b",
    "bypass": r"^(greenfield )?bypass(es)?\b",
    "truck_layby": r"^truck lay",
}


def _claim(key, value, doc, line: Line | None, locator, raw=None, **kw) -> Claim:
    return Claim(key=key, value=value, doc=doc, page=line.page if line else None,
                 locator=locator, raw=(raw if raw is not None else (line.text if line else "")), **kw)


# --------------------------------------------------------------------------- DPR
def dpr_claims(c: Corpus) -> tuple[list[Claim], dict]:
    doc = "DPR"
    out: list[Claim] = []
    tables: dict = {}
    L = c.lines(doc)

    # ---- Table 6-2 Key Features of the Proposed Alignment
    s = find_label(L, r"^Table 6-2 Key Features", start=500)
    if s >= 0:
        e = find_label(L, r"^Figure 6\.1", start=s)
        seg = L[s:e]
        for feat, pat in FEATURES.items():
            i = find_label(seg, pat)
            if i >= 0:
                vals = values_after(seg, i, 1, window=3, pattern=r"^\d+\s*(nos\.?|locations)?|^\d+\s*\(")
                if vals:
                    out.append(_claim(f"count.{feat}.proposed", int(num(vals[0][0])), doc, vals[0][1],
                                      "Table 6-2 Key Features", raw=vals[0][0]))
        i = find_label(seg, r"^Road Length")
        if i >= 0:
            v = values_after(seg, i, 1, pattern=r"^\d+\.\d+\s*km")
            if v:
                out.append(_claim("length.design_km", num(v[0][0]), doc, v[0][1], "Table 6-2 Key Features", unit="km"))
        i = find_label(seg, r"^Design Speed")
        if i >= 0:
            out.append(_claim("design_speed.text", seg[i + 1].text, doc, seg[i + 1], "Table 6-2 Key Features"))
        i = find_label(seg, r"Total Length of Realignment")
        if i >= 0:
            v = values_after(seg, i, 1, window=4, pattern=r"^\d+\.\d+\s*km")
            if v:
                out.append(_claim("length.realign_plus_bypass_km", num(v[0][0]), doc, v[0][1],
                                  "Table 6-2 Key Features", unit="km"))

    # ---- Table 6-8-like structure summary: Retain | Widening | Reconstruction | New | Total
    s = find_label(L, r"Widening Reconstruction")
    if s >= 0:
        seg = L[s: s + 90]
        rows = {}
        for feat in ["flyover", "major_bridge", "minor_bridge", "vup", "lvup", "pup", "box_culvert",
                     "pipe_culvert", "fob"]:
            pat = {"vup": r"^vehicular", "lvup": r"^light vehicular", "pup": r"^pedestrian"}.get(feat, FEATURES[feat])
            i = find_label(seg, pat)
            if i < 0:
                continue
            start = i + (2 if feat in ("vup", "lvup", "pup", "fob") else 1)
            cells = []
            for j in range(start, min(len(seg), start + 6)):
                t = seg[j].text
                if re.match(r"^(-|\d+(\s*nos\.?)?)$", t, re.I):
                    cells.append(seg[j])
                if len(cells) == 5:
                    break
            if len(cells) == 5:
                v = [0 if x.text.strip() == "-" else int(num(x.text)) for x in cells]
                rows[feat] = (v, cells)
                out.append(_claim(f"count.{feat}.proposed", v[4], doc, cells[4],
                                  "Structure summary (Retain/Widen/Recon/New/Total)", raw=cells[4].text))
        tables["dpr_structure_summary"] = rows

    # ---- Table 14-1 Salient features (Current road | Proposed)
    s = find_label(L, r"^Table 14-1 Salient")
    if s >= 0:
        seg = L[s: s + 120]
        for feat in ["major_bridge", "minor_bridge", "box_culvert", "pipe_culvert", "flyover",
                     "fob", "vup", "lvup", "pup", "toll_plaza", "realignment", "bypass",
                     "curve_improvement", "truck_layby"]:
            pat = {"vup": r"^vehicular underpass", "lvup": r"^light vehicular", "pup": r"^pedestrian",
                   "fob": r"^foot over", "flyover": r"^flyover", "bypass": r"^bypasses proposed",
                   "realignment": r"^realignments", "curve_improvement": r"^curve improvements"}.get(feat, FEATURES[feat])
            i = find_label(seg, pat)
            if i < 0:
                continue
            vals = values_after(seg, i, 2, window=5, pattern=r"^(-|\d+)(\s|$)")
            if len(vals) == 2:
                cur, prop = vals
                if cur[0].strip() != "-":
                    out.append(_claim(f"count.{feat}.existing", int(num(cur[0])), doc, cur[1],
                                      "Table 14-1 Salient features (Current road)", raw=cur[0]))
                out.append(_claim(f"count.{feat}.proposed", 0 if prop[0].strip() == "-" else int(num(prop[0])),
                                  doc, prop[1], "Table 14-1 Salient features (Proposed)", raw=prop[0]))
        i = find_label(seg, r"^Design Length")
        if i >= 0:
            v = values_after(seg, i, 1, pattern=r"^\d+\.\d+\s*km")
            if v:
                out.append(_claim("length.design_km", num(v[0][0]), doc, v[0][1], "Table 14-1 Salient features", unit="km"))

    # ---- Existing-structure inventory list ("1.Major Bridges = 01 Nos.")
    for ln in L:
        m = re.match(r"^\d+\.\s*(Major Bridges?|Minor Bridges?|Box Culverts?|Pipe Culverts?|VUP|LVUP|PUP)\s*=\s*(\d+|Nil)", ln.text, re.I)
        if m and ln.page < 15:
            name = m.group(1).lower().rstrip("s")
            feat = {"major bridge": "major_bridge", "minor bridge": "minor_bridge", "box culvert": "box_culvert",
                    "pipe culvert": "pipe_culvert", "vup": "vup", "lvup": "lvup", "pup": "pup"}.get(name)
            if feat:
                val = 0 if m.group(2).lower() == "nil" else int(m.group(2))
                out.append(_claim(f"count.{feat}.existing", val, doc, ln, "Existing structure inventory (Sec. 1)",
                                  raw=ln.text))

    # ---- Lengths stated in prose
    for ln in L:
        for m in re.finditer(r"design length of the proposed highway\s*alignment is (\d+\.\d+)\s*km", ln.text, re.I):
            out.append(_claim("length.design_km", float(m.group(1)), doc, ln, "Sec. 6.1 text", raw=m.group(1)))
        m = re.search(r"total length of the project corridor is approximately (\d+\.\d+)", ln.text, re.I)
        if m:
            out.append(_claim("length.existing_km", float(m.group(1)), doc, ln, "Sec. 1 text", raw=m.group(1)))
        m = re.search(r"realignment.*?of (\d+(?:\.\d+)?)\s*km", ln.text, re.I)
        if m and "wildlife" in (ln.text.lower()):
            out.append(_claim("length.realignment_km", float(m.group(1)), doc, ln, "Sec. 6.2 text", raw=m.group(1) + " km"))
        m = re.search(r"bypass of (\d+(?:\.\d+)?)\s*km", ln.text, re.I)
        if m:
            out.append(_claim("length.bypass_km", float(m.group(1)), doc, ln, "Sec. 6.2 text", raw=m.group(1) + " km"))
    # Proposed structure lists (Table 6-10 VUP, 6-11 LVUP, 6-12 PUP) -> counted rows
    for feat, title, nxt in [("vup", r"^Table 6-10 Proposed VUP", r"^Table 6-11"),
                             ("lvup", r"^Table 6-11 Proposed LVUP", r"^Table 6-12"),
                             ("pup", r"^Table 6-12 Proposed PUP", r"^(Table 6-13|6\.\d+\.)")]:
        s = find_label(L, title, start=1000)
        if s >= 0:
            e = find_label(L, nxt, start=s + 1)
            rows = rows_by_serial(L[s:e if e > 0 else s + 300])
            tables[f"dpr_list_{feat}"] = rows
            if rows:
                out.append(Claim(key=f"count.{feat}.proposed", value=len(rows), doc=doc, page=rows[-1].page,
                                 locator=f"{L[s].text} (rows counted)", raw=rows[-1].raw_chainages[0],
                                 note="count of listed rows"))
    # Code references
    tables["dpr_text"] = "\n".join(x.text for x in L)
    return out, tables


# --------------------------------------------------------------------------- Schedule A
def schedule_a(c: Corpus) -> tuple[list[Claim], dict]:
    doc = "SCH-A"
    out: list[Claim] = []
    t: dict = {}
    L = c.lines(doc)

    for ln in L:
        m = re.search(r"over a length of (\d+\.\d+)\s*km", ln.text, re.I)
        if m:
            out.append(_claim("length.existing_km", float(m.group(1)), doc, ln, "Annex-I A. Project Highway", raw=m.group(1)))
        m = re.search(r"except for a (\d+)\s*m section where the", ln.text, re.I)
        if m:
            out.append(_claim("length.existing_4lane_m", float(m.group(1)), doc, ln, "Annex-I A. Project Highway",
                              raw=m.group(1) + " m"))
        m = re.search(r"expansion of (\d+\.\d+)\s*km", ln.text, re.I)
        if m:
            out.append(_claim("length.design_km", float(m.group(1)), doc, ln, "Annex-IV (Environment)", raw=m.group(1) + " km"))

    # Annex-I lane configuration table: From | To | Length(km) | District | Existing Lane Configuration
    s, seg = c.section(doc, r"^Existing Lane Configuration", r"^Total Length")
    lane_rows = []
    i = 0
    while i + 3 < len(seg):
        if ch.is_chainage(seg[i].text) and ch.is_chainage(seg[i + 1].text) and re.match(r"^\d+\.\d+$", seg[i + 2].text):
            lane_rows.append(dict(page=seg[i].page, frm=ch.parse(seg[i].text), to=ch.parse(seg[i + 1].text),
                                  raw_from=seg[i].text, raw_to=seg[i + 1].text,
                                  length_km=float(seg[i + 2].text), district=seg[i + 3].text,
                                  config=seg[i + 4].text if i + 4 < len(seg) else ""))
            i += 5
        else:
            i += 1
    t["lane_config"] = lane_rows

    # Section C: connecting road junctions
    _, seg = c.section(doc, r"^C\. Details of connecting road", r"^2\. Land")
    t["junctions"] = rows_by_serial(seg)
    # 2. Land
    _, seg = c.section(doc, r"^2\. Land", r"^A\. Built-up")
    t["land"] = rows_by_serial(seg, n_ch=2)
    # Built-up
    _, seg = c.section(doc, r"^A\. Built-up", r"^3\. Carriageway")
    t["builtup"] = rows_by_serial(seg, n_ch=2)
    # 3. Carriageway
    _, seg = c.section(doc, r"^3\. Carriageway", r"^4\. Major Bridges")
    t["carriageway"] = rows_by_serial(seg, n_ch=2)
    # Structures
    _, seg = c.section(doc, r"^4\. Major Bridges", r"^5\. Railway")
    t["major_bridges"] = _major_bridge_rows(seg)
    _, seg = c.section(doc, r"^8\. Minor Bridges", r"^9\. Culverts")
    t["minor_bridges"] = rows_by_serial(seg)
    _, seg = c.section(doc, r"^9\. Culverts", r"^10\. Total number")
    t["culverts"] = rows_by_serial(seg)
    # ROW
    _, seg = c.section(doc, r"^Right of Way \(RoW\)", r"^PROW is attached")
    t["row"] = rows_by_serial(seg, n_ch=2)

    # 10. Total number of structures (declared totals)
    s, seg = c.section(doc, r"^10\. Total number of structures", r"^11\. Bus bays")
    for feat, pat in [("major_bridge", r"major bridges"), ("minor_bridge", r"minor bridges"),
                      ("box_culvert", r"box culverts"), ("pipe_culvert", r"pipe culverts"),
                      ("canal_syphon", r"canal syphon"), ("vup", r"underpasses")]:
        i = find_label(seg, pat)
        if i >= 0 and i + 1 < len(seg):
            v = seg[i + 1]
            val = 0 if v.text.strip() == "-" else int(num(v.text) or 0)
            out.append(_claim(f"count.{feat}.existing", val, doc, v, "Sec. 10 Total number of structures", raw=v.text))
    # Counted from lists
    mb = t["major_bridges"]
    if mb:
        out.append(Claim("count.major_bridge.existing", len(mb), doc, mb[-1]["page"], "Sec. 4 Major Bridges (rows counted)",
                         raw=mb[-1]["raw"], note="count of listed rows"))
    for feat, key in [("minor_bridge", "minor_bridges")]:
        rows = t[key]
        if rows:
            out.append(Claim(f"count.{feat}.existing", len(rows), doc, rows[-1].page,
                             f"Sec. 8 Minor Bridges (rows counted)", raw=rows[-1].raw_chainages[0], note="count of listed rows"))
    cul = t["culverts"]
    if cul:
        box = [r for r in cul if r.cells and "box" in r.cells[0].lower()]
        pipe = [r for r in cul if r.cells and "pipe" in r.cells[0].lower()]
        syph = [r for r in cul if "syphon" in r.text.lower()]
        for feat, rows in [("box_culvert", box), ("pipe_culvert", pipe), ("canal_syphon", syph)]:
            if rows:
                out.append(Claim(f"count.{feat}.existing", len(rows), doc, rows[-1].page,
                                 "Sec. 9 Culverts (rows counted)", raw=rows[-1].raw_chainages[0],
                                 note="count of listed rows" + (" (pipe count includes canal syphons)" if feat == "pipe_culvert" else "")))
    return out, t


def _major_bridge_rows(seg: list[Line]) -> list[dict]:
    rows = []
    for i, ln in enumerate(seg):
        if ch.is_chainage(ln.text) and i > 0:
            rows.append(dict(page=ln.page, chainage=ch.parse(ln.text), raw=ln.text, river=seg[i - 1].text))
    return rows


# --------------------------------------------------------------------------- Schedule B
def schedule_b(c: Corpus) -> tuple[list[Claim], dict]:
    doc = "SCH-B"
    out: list[Claim] = []
    t: dict = {}
    L = c.lines(doc)

    # Realignment (2.3.3) and bypass (2.3.4) tables share one layout:
    # Name | Existing From | To | Design From | To | Length
    def _ex_design_rows(seg):
        rows = []
        for i, ln in enumerate(seg):
            if i + 5 < len(seg) and all(ch.is_chainage(seg[i + k].text) for k in range(1, 5)) \
                    and re.match(r"^\d+\.\d+$", seg[i + 5].text):
                rows.append(dict(name=ln.text, page=ln.page,
                                 ex_from=ch.parse(seg[i + 1].text), ex_to=ch.parse(seg[i + 2].text),
                                 d_from=ch.parse(seg[i + 3].text), d_to=ch.parse(seg[i + 4].text),
                                 raws=[seg[i + k].text for k in range(1, 6)], length_km=float(seg[i + 5].text),
                                 length_line=seg[i + 5]))
        return rows

    for key, start, end, label in [("bypass", r"^2\.3\.4 Greenfield Bypass", r"^2\.4", "2.3.4 Greenfield Bypass table"),
                                   ("realignment", r"^2\.3\.3 Realignments", r"^2\.3\.4", "2.3.3 Realignments table")]:
        t[key] = _ex_design_rows(c.section(doc, start, end)[1])
        for r in t[key]:
            out.append(_claim(f"length.{key}_km", r["length_km"], doc, r["length_line"], label, raw=r["raws"][4]))

    # Proposed structure lists
    # (key, start, end, label). Keys with a 3rd part (.new/.reconstruction) are
    # compared with the matching column of the DPR structure summary table.
    lists = [
        ("major_bridge.new", r"^A\. Major Bridges \(Main Carriageway\)", r"^B\. Minor Bridges", "7.3.2 A. New Major Bridges"),
        ("minor_bridge.new", r"^B\. Minor Bridges \(Main Carriageway\)", r"^7\.3\.3", "7.3.2 B. New Minor Bridges"),
        ("bridge.reconstruct_or_widen", r"^7\.3\.1 Existing bridges to be re-constructed", r"^7\.3\.2", "7.3.1 Existing bridges to be reconstructed/widened"),
        ("vup.proposed", r"^2\.9\.2 Vehicle Underpasses", r"^2\.9\.3", "2.9.2 Vehicle Underpasses"),
        ("lvup.proposed", r"^2\.9\.3 Light Vehicle Underpasses", r"^2\.9\.4", "2.9.3 Light Vehicle Underpasses"),
        ("pup.proposed", r"^2\.9\.5 Cattle/ Pedestrian Underpasses", r"^2\.9\.[6-9]", "2.9.5 Cattle/Pedestrian Underpasses"),
        ("flyover.proposed", r"^2\.9\.8 Flyovers", r"^2\.(9\.9|10)", "2.9.8 Flyovers"),
        ("pipe_culvert.proposed", r"^7\.2\.2 New/ Reconstruction of existing RCC pipe", r"^7\.2\.3 Widening", "7.2.2 Additional pipe culverts"),
        ("box_culvert.new", r"^A\. Details of New Construction of Box Culverts", r"^7\.2\.6 Widening", "7.2.5 A. New Box Culverts"),
        ("box_culvert.widening", r"^7\.2\.6 Widening of existing box", r"^7\.2\.7", "7.2.6 Widening of existing box culverts"),
        ("culvert.reconstruction", r"^7\.2\.8 Reconstruction of Existing Culverts", r"^7\.2\.9", "7.2.8 Reconstruction of existing culverts"),
    ]
    for key, a, b, label in lists:
        _, seg = c.section(doc, a, b)
        rows = rows_by_serial(seg)
        t[f"list_{key}"] = rows
        if rows:
            out.append(Claim(f"count.{key}", len(rows), doc, rows[-1].page, f"{label} (rows counted)",
                             raw=rows[-1].raw_chainages[0], note="count of listed rows"))
    t["text"] = "\n".join(x.text for x in L)
    return out, t


# --------------------------------------------------------------------------- Pavement composition
PAV_LAYERS = {"BC": r"^BC\b", "DBM": r"^DBM\b", "WMM": r"(WMM|wet mix)", "GSB": r"^GSB\b"}


def pavement_dpr(c: Corpus) -> list[Claim]:
    doc = "DPR"
    L = c.lines(doc)
    s = find_label(L, r"^Table 6-6 Proposed Pavement Composition")
    out = []
    if s < 0:
        return out
    seg = L[s: s + 30]
    for layer, pat in PAV_LAYERS.items():
        i = find_label(seg, pat)
        if i >= 0:
            v = values_after(seg, i, 1, window=3, pattern=r"^\d+\s*mm")
            if v:
                out.append(_claim(f"pavement.mcw.{layer}_mm", int(num(v[0][0])), doc, v[0][1],
                                  "Table 6-6 Pavement Composition (MCW)", raw=v[0][0], unit="mm"))
    return out


# --------------------------------------------------------------------------- Code references
CODE_PATTERNS = {
    "IRC:SP:73": r"IRC\s*:?\s*SP\s*:?\s*73",
    "IRC:SP:84": r"IRC\s*:?\s*SP\s*:?\s*84",
    "IRC:SP:87": r"IRC\s*:?\s*SP\s*:?\s*87",
}


def code_references(c: Corpus) -> list[Claim]:
    out = []
    for doc in ["DPR", "SCH-A", "SCH-B", "SCH-C", "SCH-D"]:
        if not c.has(doc):
            continue
        for ln in c.lines(doc):
            for code, pat in CODE_PATTERNS.items():
                m = re.search(pat + r"[\s:-]*(\d{4})?", ln.text, re.I)
                if m:
                    out.append(Claim(f"code_ref.{code}", m.group(0).strip(), doc, ln.page, "", raw=m.group(0).strip(),
                                     note=ln.text[:160]))
    return out

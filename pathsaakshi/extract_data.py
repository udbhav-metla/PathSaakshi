"""Extract Claims from the structured files: cost estimate (xlsx),
curve reports (xlsx) and the alignment (kmz)."""
from __future__ import annotations

import math
import re
import zipfile
from functools import lru_cache

import openpyxl

from . import chainage as ch
from .corpus import Corpus
from .textparse import num

EXCEL_ERRORS = ("#N/A", "#VALUE!", "#REF!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!")


@lru_cache(maxsize=4)
def _wb(path: str):
    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def _sheet(c: Corpus, doc: str, name: str):
    """The named worksheet, or None when the document or the sheet is absent (uploaded packages vary)."""
    if not c.has(doc):
        return None
    wb = _wb(str(c.paths[doc]))
    return wb[name] if name in wb.sheetnames else None


def _m(v) -> float | None:
    """'300.000m' -> 300.0 ; '100 km/h' -> 100"""
    return num(v) if v is not None else None


# --------------------------------------------------------------------------- curves
def horizontal_curves(c: Corpus) -> list[dict]:
    ws = _sheet(c, "CURVE", "HCR Data ")
    if ws is None:
        return []
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    hdr = {str(h).strip(): i for i, h in enumerate(rows[0]) if h}
    out = []
    for rn, r in enumerate(rows[1:], start=2):
        if r[hdr["Type"]] is None:
            continue
        out.append(dict(
            row=rn, no=r[hdr["No."]], number=r[hdr["Number"]], type=str(r[hdr["Type"]]),
            length=_m(r[hdr["Length"]]), min_spiral=_m(r[hdr["Minimum Spiral Length"]]),
            radius=_m(r[hdr["Radius"]]), min_radius=_m(r[hdr["Minimum Radius"]]),
            speed=_m(r[hdr["Design Speed"]]), start=ch.parse(r[hdr["Start Station"]]),
            end=ch.parse(r[hdr["End Station"]]), raw_start=r[hdr["Start Station"]], raw_end=r[hdr["End Station"]],
            table=r[hdr["Minimum Radius Table"]],
        ))
    return out


def vertical_curves(c: Corpus) -> list[dict]:
    ws = _sheet(c, "CURVE", "VCR DATA")
    if ws is None:
        return []
    rows = list(ws.iter_rows(values_only=True))
    out = []
    for rn, r in enumerate(rows[1:], start=2):
        if r[0] is None or r[6] is None:
            continue
        out.append(dict(row=rn, no=r[0], pvi=ch.parse(r[1]), raw_pvi=r[1], kind=str(r[6]), length=_m(r[8]),
                        k=_m(r[9]), speed=_m(r[15]), k_ssd=_m(r[16]), k_hsd=_m(r[18])))
    return out


# --------------------------------------------------------------------------- cost estimate
def excel_error_cells(c: Corpus, doc: str = "COST", limit_per_sheet: int = 400) -> list[dict]:
    """Cells showing Excel errors (#N/A, #VALUE! ...) - broken formulas in the estimate."""
    if not c.has(doc):
        return []
    wb = _wb(str(c.paths[doc]))
    out = []
    for ws in wb.worksheets:
        n = 0
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if isinstance(v, str) and v.strip() in EXCEL_ERRORS:
                    out.append(dict(sheet=ws.title, cell=cell.coordinate, value=v.strip()))
                    n += 1
                    if n >= limit_per_sheet:
                        break
            if n >= limit_per_sheet:
                break
    return out


def recap(c: Corpus, sheet: str) -> dict:
    """Recapitulation sheet: item amounts and the declared total civil cost."""
    ws = _sheet(c, "COST", sheet)
    if ws is None:
        return {}
    items, total, lines = [], None, []
    for rn, r in enumerate(ws.iter_rows(values_only=True), start=1):
        vals = [v for v in r if v is not None]
        if not vals:
            continue
        lines.append((rn, r))
        if isinstance(vals[0], (int, float)) and len(vals) >= 3 and isinstance(vals[2], (int, float)):
            items.append(dict(row=rn, sr=vals[0], desc=str(vals[1]), amount=float(vals[2]),
                              crore=float(vals[3]) if len(vals) > 3 and isinstance(vals[3], (int, float)) else None))
        elif isinstance(vals[0], str) and vals[0].lower().startswith("total civil cost") and total is None:
            total = dict(row=rn, desc=vals[0], amount=float(vals[1]))
    pct = []
    for rn, r in lines:
        vals = [v for v in r if v is not None]
        desc = next((str(v) for v in vals if isinstance(v, str) and "@" in v and "%" in v), None)
        nums = [v for v in vals if isinstance(v, (int, float))]
        if desc and nums:
            m = re.search(r"@\s*(\d+(?:\.\d+)?)\s*%", desc)
            pct.append(dict(row=rn, desc=desc, pct=float(m.group(1)) if m else None, amount=float(nums[0])))
    labelled = {}
    for rn, r in lines:
        vals = [v for v in r if v is not None]
        if vals and isinstance(vals[0], str) and re.fullmatch(r"\([A-E]\)", vals[0].strip()):
            nums = [v for v in vals if isinstance(v, (int, float))]
            if nums:
                labelled.setdefault(vals[0].strip(), []).append(dict(row=rn, desc=str(vals[1]), amount=float(nums[0])))
    return dict(sheet=sheet, items=items, total=total, pct=pct, labelled=labelled)


def cost_bridges(c: Corpus) -> list[dict]:
    """'Bridge' sheet: chainage, span arrangement, deck width, area, amount per bridge."""
    ws = _sheet(c, "COST", "Bridge")
    if ws is None:
        return []
    out, kind = [], None
    for rn, r in enumerate(ws.iter_rows(values_only=True), start=1):
        vals = [v for v in r if v is not None]
        if not vals:
            continue
        if isinstance(vals[0], str) and vals[0].strip() in ("Minor Bridges", "Major Bridges"):
            kind = "minor_bridge" if vals[0].strip().startswith("Minor") else "major_bridge"
            continue
        if kind and isinstance(vals[0], (int, float)) and len(vals) > 8 and isinstance(vals[1], (int, float)) \
                and isinstance(vals[2], str) and "bridge" in vals[2].lower():
            try:
                xi = vals.index("x")
            except ValueError:
                continue
            n_sp, sp = vals[xi - 1], vals[xi + 1]
            tail = vals[xi + 2:]
            proposal = next((t for t in tail if isinstance(t, str)), "")
            nums = [t for t in tail if isinstance(t, (int, float))]
            if len(nums) < 4:
                continue
            out.append(dict(row=rn, kind=kind, chainage=float(vals[1]), n_spans=float(n_sp), span=float(sp),
                            proposal=proposal, deck_width=nums[0], area=nums[1], amount=nums[2], rate=nums[3]))
    return out


# --------------------------------------------------------------------------- KMZ alignment
def kmz_markers(c: Corpus) -> list[dict]:
    """Chainage markers (name '12+400') with WGS84 coordinates from the KMZ."""
    if not c.has("KMZ"):
        return []
    z = zipfile.ZipFile(c.paths["KMZ"])
    kml = z.read([n for n in z.namelist() if n.endswith(".kml")][0]).decode("utf-8", "ignore")
    out = []
    for m in re.finditer(r"<Placemark>\s*<name>(\d{1,3}\+\d{3})</name>.*?<coordinates>\s*([-\d.]+),([-\d.]+)",
                         kml, re.S):
        out.append(dict(name=m.group(1), chainage=ch.parse(m.group(1)), lon=float(m.group(2)), lat=float(m.group(3))))
    out.sort(key=lambda d: d["chainage"])
    return out


def haversine(lat1, lon1, lat2, lon2) -> float:
    R = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

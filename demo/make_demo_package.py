"""Build a small, entirely fictional DPR package with planted contradictions, for trying PathSaakshi.

    python demo/make_demo_package.py          -> web/public/demo-package.zip (served at /demo-package.zip)

Project: "Devgarh - Ranipur Section of NH-999", a made-up 24.5 km four-laning. No real road,
document or value is used. Planted problems, each one a rule should catch:
  Schedule D names the two-lane manual IRC:SP:73          -> STD-MAN (Critical)
  curve C-3: radius 300 m at 100 km/h (minimum ~358 m)     -> GEO-RAD (Critical)
  spiral S-4 shorter than its minimum                      -> GEO-SPI
  new box culverts: DPR 8, Schedule B lists 7              -> XDC-CNT
  vehicular underpasses: DPR 4, Schedule B lists 3         -> XDC-CNT
  design length: DPR 24.500 km, Schedule A 24.350 km       -> XDC-VAL
  DBM thickness: DPR 110 mm, pavement report 90 mm         -> XDC-VAL
  bridge at 28+750: estimate 3 x 20 m, Schedule B 3 x 25 m -> CST-SPAN
  minor bridge 22+400: amount / area != stated rate        -> CST-RATE
  minor bridge 31+600: unit cost far above the others      -> CST-OUT
  '#REF!' cells in the culvert measurement sheet           -> CST-ERR
  titles end at 34+500, the KMZ alignment at 34+400        -> XDC-END
"""
from __future__ import annotations

import io
import math
import sys
import zipfile
from pathlib import Path

import openpyxl
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "public" / "demo-package.zip"
START, END = 10_000, 34_400          # KMZ alignment (design chainage, m)
fmt = lambda m: f"{int(m) // 1000}+{int(m) % 1000:03d}"


def pdf(lines: list[str], per_page: int = 58) -> bytes:
    """One text line per PDF line, like the one-cell-per-line text real DPR tables produce."""
    doc = pymupdf.open()
    for i in range(0, max(len(lines), 1), per_page):
        page = doc.new_page(width=595, height=842)
        y = 48
        for t in lines[i:i + per_page]:
            page.insert_text((48, y), t, fontsize=9, fontname="helv")
            y += 13
    return doc.tobytes(garbage=3, deflate=True)


def filler(n: int, topic: str) -> list[str]:
    return [f"{topic}: fictional narrative text for the demonstration package, paragraph line {k + 1}." for k in range(n)]


def dpr() -> bytes:
    cover = ["Consultancy Services for Preparation of Detailed Project Report",
             "Upgradation to 4-Lane of Devgarh - Ranipur Section of NH-999",
             "Draft Detailed Project Report - Main Report",
             "Design Ch. 10+000 to 34+500",
             "Fictional demonstration package, not a real project",
             "Prepared for testing PathSaakshi"]
    body = cover + filler(40, "1 Introduction") + [
        "The design length of the proposed highway alignment is 24.500 km",
        "The project includes a greenfield bypass of 3.200 km around Ranipur.",
        "Geometric design follows IRC:SP:84-2019 for four-laning.",
    ] + filler(470, "5 Surveys and investigations") + [
        "Table 6-2 Key Features of the Proposed Alignment",
        "Road Length", "24.500 km",
        "Design Speed", "100 km/h (plain terrain)",
        "Major Bridge", "3 Nos.",
        "Box Culvert", "14 Nos.",
        "Vehicular Underpass", "4 Nos.",
        "Figure 6.1 Typical cross section",
        "Table 6-6 Proposed Pavement Composition",
        "BC", "40 mm", "DBM", "110 mm", "WMM", "250 mm", "GSB", "200 mm",
        "Table 6-8 Structure summary",
        "Structure Retain Widening Reconstruction New Total",
        "Widening Reconstruction",
        "Major Bridge", "-", "-", "1", "2", "3",
        "Box Culvert", "-", "2", "4", "8", "14",
    ] + filler(30, "7 Cost estimate")
    return pdf(body)


def schedule_a() -> bytes:
    return pdf(["Schedule A - Site of the Project",
                "The Project Highway runs over a length of 24.200 km of the existing road.",
                "The proposal is for an expansion of 24.350 km to four lanes.",
                "Reference standard: IRC:SP:84-2019"] + filler(20, "Annex-I"))


def schedule_b() -> bytes:
    rows = lambda items: [x for i, it in enumerate(items, 1) for x in (str(i), *it)]
    return pdf(["Schedule B - Development of the Project Highway",
                "Specifications as per IRC:SP:84-2019",
                "2.3.4 Greenfield Bypass",
                "Ranipur", "20+100", "23+100", "20+000", "23+200", "3.200",
                "2.4 Service roads",
                "2.9.2 Vehicle Underpasses",
                *rows([("12+600", "1 x 12.0 x 5.5"), ("18+950", "1 x 12.0 x 5.5"), ("26+300", "1 x 12.0 x 5.5")]),
                "2.9.3 Light Vehicle Underpasses",
                "7.2.5 Box culverts",
                "A. Details of New Construction of Box Culverts",
                *rows([("11+200", "1 x 3.0 x 3.0"), ("13+750", "1 x 2.0 x 2.0"), ("16+100", "2 x 3.0 x 3.0"),
                       ("19+400", "1 x 3.0 x 3.0"), ("24+050", "1 x 2.0 x 2.0"), ("27+900", "1 x 3.0 x 3.0"),
                       ("32+250", "1 x 3.0 x 3.0")]),
                "7.2.6 Widening of existing box culverts",
                "7.3.2 Additional new bridges",
                "A. Major Bridges (Main Carriageway)",
                *rows([("15+200", "2 x 30.00", "Devi river"), ("28+750", "3 x 25.00", "Kali nadi")]),
                "B. Minor Bridges (Main Carriageway)",
                *rows([("14+300", "1 x 15.00"), ("22+400", "2 x 12.00"), ("25+800", "1 x 18.00"), ("31+600", "1 x 20.00")]),
                "7.3.3 Railway over bridges"] + filler(15, "Schedule B notes"))


def schedule_d() -> bytes:
    return pdf(["Schedule D - Specifications and Standards",
                "1. The Concessionaire shall comply with the Specifications and Standards.",
                "the Manual means IRC:SP:73-2018 Manual of Specifications and Standards"] + filler(15, "Schedule D"))


def pavement() -> bytes:
    return pdf(["Pavement Design Report", "Crust Composition (As per IRC 37-2018)",
                "BC", "40", "DBM", "90", "WMM", "250", "GSB", "200"] + filler(20, "Pavement design"))


def xlsx(build) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    build(wb)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def cost(wb):
    ws = wb.create_sheet("Bridge")
    ws.append(["Sr", "Chainage", "Structure", "Name", "Spans", "", "Span (m)", "Proposal", "Deck width", "Area", "Amount", "Rate"])
    ws.append(["Major Bridges"])
    ws.append([1, 15200, "Major Bridge", "Devi river", 2, "x", 30, "New construction", 24.5, 1470, 73_500_000, 50_000])
    ws.append([2, 28750, "Major Bridge", "Kali nadi", 3, "x", 20, "New construction", 24.5, 1470, 73_500_000, 50_000])
    ws.append(["Minor Bridges"])
    for sr, chn, n, sp, area, amount, rate in [(1, 14300, 1, 15, 367.5, 14_700_000, 40_000),
                                               (2, 22400, 2, 12, 588.0, 26_000_000, 40_000),
                                               (3, 25800, 1, 18, 441.0, 17_640_000, 40_000),
                                               (4, 31600, 1, 20, 490.0, 39_200_000, 80_000)]:
        ws.append([sr, chn, "Minor Bridge", "stream", n, "x", sp, "New construction", 24.5, area, amount, rate])
    for s in ("RECAP (HAM)", "RECAP (EPC)"):   # empty: servers before the missing-sheet fix expect them
        wb.create_sheet(s).append(["Sr", "Item", "Amount (Rs)"])
    m = wb.create_sheet("Culvert measurement")
    m.append(["Chainage", "Type", "Length", "Quantity"])
    for chn, q in [("11+200", 45.2), ("13+750", "#REF!"), ("16+100", 88.0), ("19+400", "#REF!")]:
        m.append([chn, "Box culvert", 24.5, q])


def curves(wb):
    ws = wb.create_sheet("HCR Data ")
    ws.append(["No.", "Number", "Type", "Length", "Minimum Spiral Length", "Radius", "Minimum Radius",
               "Design Speed", "Start Station", "End Station", "Minimum Radius Table"])
    elems = [("T-1", "Tangent", 1800, None, None), ("S-1", "Spiral", 90, 85, None), ("C-1", "Curve", 420, None, 600),
             ("S-2", "Spiral", 90, 85, None), ("T-2", "Tangent", 2600, None, None), ("S-3", "Spiral", 100, 95, None),
             ("C-3", "Curve", 260, None, 300), ("S-4", "Spiral", 70, 95, None), ("T-3", "Tangent", 3100, None, None)]
    s = START
    for i, (num, kind, length, smin, r) in enumerate(elems, 1):
        e = s + length
        ws.append([i, num, kind, f"{length:.3f}m", f"{smin:.3f}m" if smin else None, f"{r:.3f}m" if r else None,
                   "358.000m" if kind == "Curve" else None, "100 km/h", f"{fmt(s)}.000", f"{fmt(e)}.000", "IRC"])
        s = e
    wb.create_sheet("VCR DATA").append(["No.", "PVI Station"])   # empty: see RECAP above


def kmz() -> bytes:
    """Markers every 100 m along a gentle S-curve, spaced by true ground distance."""
    lat0, lon0, k = 23.20, 77.30, 111_320 * math.cos(math.radians(23.2))
    x = y = 0.0
    pts = []
    for i in range((END - START) // 100 + 1):
        heading = math.radians(55 + 25 * math.sin(i / 60))
        pts.append((START + 100 * i, lat0 + y / 110_540, lon0 + x / k))
        x, y = x + 100 * math.sin(heading), y + 100 * math.cos(heading)
    pm = "".join(f"<Placemark><name>{fmt(c)}</name><Point><coordinates>{lon:.7f},{lat:.7f},0</coordinates></Point></Placemark>"
                 for c, lat, lon in pts)
    kml = f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>{pm}</Document></kml>'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", kml)
    return b.getvalue()


def main(out: Path = OUT):
    files = {
        "Devgarh-Ranipur Draft DPR - Main Report.pdf": dpr(),
        "Schedule A - Devgarh-Ranipur.pdf": schedule_a(),
        "Schedule B - Devgarh-Ranipur.pdf": schedule_b(),
        "Schedule D - Devgarh-Ranipur.pdf": schedule_d(),
        "Devgarh-Ranipur Pavement Design Report.pdf": pavement(),
        "Cost Estimate - Devgarh-Ranipur.xlsx": xlsx(cost),
        "Curve Report - Devgarh-Ranipur.xlsx": xlsx(curves),
        "Devgarh-Ranipur Alignment.kmz": kmz(),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(f"Devgarh-Ranipur demo package/{name}", data)
    print(f"wrote {out} ({out.stat().st_size / 1024:.0f} KB, {len(files)} documents)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)

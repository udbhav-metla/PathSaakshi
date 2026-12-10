"""Officer-facing outputs: Excel observation register and an HTML review memo."""
from __future__ import annotations

import html
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import chainage as ch

SEV_FILL = {"Critical": "C0392B", "Major": "E67E22", "Minor": "F1C40F", "Advisory": "7F8C8D"}
FAMILY = {"XDC": "Cross-document consistency", "INT": "Internal consistency", "CHN": "Chainage integrity",
          "STD": "Standards references", "GEO": "Geometric design", "GIS": "Geospatial (KMZ)",
          "CST": "Cost estimate"}


def _cell(v):
    """Text from a DPR is untrusted: never let Excel read it as a formula."""
    return "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v


def _ev_text(f) -> str:
    parts = []
    for e in f["evidence"][:6]:
        loc = e["doc"] + (f" p.{e['page']}" if e.get("page") else "") + (f" [{e['locator']}]" if e.get("locator") else "")
        val = e.get("raw") or e.get("value")
        parts.append(f"{loc}: \"{str(val)[:80]}\"")
    if len(f["evidence"]) > 6:
        parts.append(f"... +{len(f['evidence']) - 6} more")
    return "\n".join(parts)


def _chain(f) -> str:
    a, b = f.get("chainage_from"), f.get("chainage_to")
    if a is None:
        return ""
    return ch.fmt(a) if b is None or abs(b - a) < 1 else f"{ch.fmt(a)} – {ch.fmt(b)}"


def write_excel(result: dict, path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Observations"
    hdr = ["ID", "Severity", "Category", "Observation", "Details", "Chainage", "Evidence (document, page, value)",
           "Requirement / basis", "Suggested compliance action", "Confidence", "Status", "Officer decision",
           "Officer remarks"]
    ws.append(hdr)
    for f in result["findings"]:
        ws.append([_cell(x) for x in [f["id"], f["severity"], f["category"], f["title"], f["description"], _chain(f),
                   _ev_text(f), f["requirement"], f["action"], f["confidence"], f["status"], "", ""]])
    widths = [11, 10, 22, 48, 60, 16, 60, 36, 40, 10, 20, 16, 30]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        sev = row[1].value
        row[1].fill = PatternFill("solid", fgColor=SEV_FILL.get(sev, "FFFFFF"))
        row[1].font = Font(bold=True, color="FFFFFF" if sev != "Minor" else "000000")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    s = wb.create_sheet("Coverage")
    s.append(["Check family", "Checks run", "Passed", "Findings raised"])
    st = result["stats"]
    for fam, name in FAMILY.items():
        run = st["checks"].get(fam, 0)
        s.append([name, run, st["passed"].get(fam, 0), run - st["passed"].get(fam, 0)])
    s.append([])
    s.append(["Documents processed"])
    for k, d in result["documents"].items():
        s.append([k, d["title"], d["file"]])
    for i, w in enumerate([34, 40, 70, 16], 1):
        s.column_dimensions[get_column_letter(i)].width = w
    s["A1"].font = s["B1"].font = s["C1"].font = s["D1"].font = Font(bold=True)

    c = wb.create_sheet("Extracted claims")
    c.append(["Key", "Value", "Document", "Page", "Table / section", "Raw text", "Note"])
    for cl in result["claims"]:
        c.append([_cell(x) for x in [cl["key"], str(cl["value"]), cl["doc"], cl["page"], cl["locator"], cl["raw"], cl["note"]]])
    for i, w in enumerate([38, 14, 9, 6, 50, 40, 40], 1):
        c.column_dimensions[get_column_letter(i)].width = w
    wb.save(path)


def write_html(result: dict, path: Path):
    st = result["stats"]
    e = html.escape
    sev_counts = " ".join(
        f'<span class="pill" style="background:#{SEV_FILL[s]}">{s}: {st["by_severity"].get(s, 0)}</span>'
        for s in SEV_FILL)
    rows = []
    for f in result["findings"]:
        ev = "<br>".join(e(x) for x in _ev_text(f).split("\n"))
        rows.append(f"""<tr><td><b>{e(f['id'])}</b></td>
<td><span class="pill" style="background:#{SEV_FILL[f['severity']]}">{e(f['severity'])}</span></td>
<td><b>{e(f['title'])}</b><div class="d">{e(f['description'])}</div>
<div class="m"><b>Basis:</b> {e(f['requirement'] or '-')}<br><b>Action:</b> {e(f['action'] or '-')}</div></td>
<td>{e(_chain(f))}</td><td class="ev">{ev}</td><td>{e(f['status'])}</td></tr>""")
    cov = "".join(f"<tr><td>{n}</td><td>{st['checks'].get(k, 0)}</td><td>{st['passed'].get(k, 0)}</td></tr>"
                  for k, n in FAMILY.items())
    docs = "".join(f"<li><b>{k}</b> – {e(d['title'])} <span class='d'>({e(d['file'])})</span></li>"
                   for k, d in result["documents"].items())
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>DPR Review Observations – PathSaakshi</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:28px;color:#1d2733}}h1{{margin:0;color:#1F3A5F}}
.sub{{color:#5b6b7c;margin:4px 0 18px}}table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border:1px solid #d5dde6;padding:6px 8px;vertical-align:top}}th{{background:#1F3A5F;color:#fff;text-align:left}}
.pill{{color:#fff;border-radius:10px;padding:2px 8px;font-size:12px;font-weight:600;white-space:nowrap}}
.d{{color:#3c4a59;margin-top:4px}}.m{{color:#3c4a59;margin-top:6px;font-size:12px}}.ev{{font-family:Consolas,monospace;font-size:11.5px}}
.banner{{background:#fff7e0;border:1px solid #f0d58a;padding:10px 14px;border-radius:6px;margin:14px 0}}</style></head><body>
<h1>DPR Review Observations</h1>
<div class="sub">{e(result['project'])} · generated {e(result['generated'])} by PathSaakshi (evidence-first DPR cross-checker)</div>
<div class="banner"><b>Machine-generated findings – for review by the Appraising Officer.</b> Every observation cites the
document, page/cell and value it relies on. No observation is final until accepted by the officer.</div>
<p>{sev_counts}</p>
<p><b>{st['findings']}</b> observations from <b>{sum(st['checks'].values())}</b> automated checks
(<b>{sum(st['passed'].values())}</b> passed) over <b>{st['claims']}</b> extracted facts, {st['hcr']} horizontal and {st['vcr']}
vertical curve elements, {st['kmz_markers']} GIS chainage markers and the full cost estimate.</p>
<h3>Coverage</h3><table style="width:auto"><tr><th>Check family</th><th>Run</th><th>Passed</th></tr>{cov}</table>
<h3>Observations</h3>
<table><tr><th>ID</th><th>Severity</th><th>Observation</th><th>Chainage</th><th>Evidence</th><th>Status</th></tr>
{''.join(rows)}</table>
<h3>Documents processed</h3><ul>{docs}</ul></body></html>"""
    path.write_text(page, encoding="utf-8")

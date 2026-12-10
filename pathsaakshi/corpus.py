"""Document registry and low-level PDF access.

The DPR package is a folder of PDFs/Excel/KMZ. We give each document a short
id (DPR, SCH-A, ...) so findings can cite it compactly. Documents are matched
by filename patterns so the same pipeline runs on any DPR package laid out
in the usual NHAI way.
"""
from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pymupdf

DOC_PATTERNS = {
    "DPR":   ("*Draft DPR*Main Report*.pdf", "Draft DPR - Main Report"),
    "SCH-A": ("Schedule A*.pdf", "Schedule A - Site of the Project"),
    "SCH-B": ("Schedule B*.pdf", "Schedule B - Development of the Project"),
    "SCH-C": ("Schedule C*.pdf", "Schedule C - Project Facilities"),
    "SCH-D": ("Schedule D*.pdf", "Schedule D - Specifications & Standards"),
    "TCS-SCH": ("TCS Schedule*.pdf", "Typical Cross Section Schedule"),
    "TCS-DRG": ("*TCS -*.pdf", "Typical Cross Section Drawings"),
    "PAV":   ("*Pavement Design Report*.pdf", "Pavement Design Report"),
    "TRAFFIC": ("*Traffic Survey Report*.pdf", "Traffic Survey Report"),
    "PP":    ("*Plan & Profile.pdf", "Plan & Profile Drawings"),
    "FURN":  ("*Road Furniture Drawing*.pdf", "Road Furniture Drawings"),
    "COST":  ("Cost Estimate*.xlsx", "Cost Estimate (Excel)"),
    "CURVE": ("Curve Report*.xlsx", "Horizontal/Vertical Curve Reports (Excel)"),
    "KMZ":   ("*Alignment*.kmz", "Alignment (KMZ)"),
}


@dataclass
class Line:
    page: int      # 1-based
    text: str


class Corpus:
    def __init__(self, data_dir: str | os.PathLike):
        self.data_dir = Path(data_dir)
        self.paths: dict[str, Path] = {}
        for f in self.data_dir.rglob("*"):
            if not f.is_file():
                continue
            for doc_id, (pat, _title) in DOC_PATTERNS.items():
                if doc_id not in self.paths and fnmatch.fnmatch(f.name, pat):
                    self.paths[doc_id] = f
        self._pdf: dict[str, pymupdf.Document] = {}
        self._lines: dict[str, list[Line]] = {}

    # ---------- access ----------
    def has(self, doc_id: str) -> bool:
        return doc_id in self.paths

    def title(self, doc_id: str) -> str:
        return DOC_PATTERNS.get(doc_id, ("", doc_id))[1]

    def filename(self, doc_id: str) -> str:
        return self.paths[doc_id].name if doc_id in self.paths else "(missing)"

    def pdf(self, doc_id: str) -> pymupdf.Document:
        if doc_id not in self._pdf:
            self._pdf[doc_id] = pymupdf.open(self.paths[doc_id])
        return self._pdf[doc_id]

    def lines(self, doc_id: str) -> list[Line]:
        """All text lines of a PDF, in reading order, tagged with page numbers."""
        if doc_id not in self._lines:
            out = []
            for i, page in enumerate(self.pdf(doc_id)):
                for t in page.get_text().splitlines():
                    t = t.strip()
                    if t:
                        out.append(Line(i + 1, t))
            self._lines[doc_id] = out
        return self._lines[doc_id]

    def page_text(self, doc_id: str, page: int) -> str:
        return self.pdf(doc_id)[page - 1].get_text()

    # ---------- sections ----------
    def section(self, doc_id: str, start: str, end: str | None = None,
                after: int = 0, max_lines: int = 20000) -> tuple[int, list[Line]]:
        """Lines between the first line matching `start` (regex, searched from
        index `after`) and the next line matching `end`. Returns (start_index, lines)."""
        lines = self.lines(doc_id)
        s_re = re.compile(start, re.I)
        e_re = re.compile(end, re.I) if end else None
        for i in range(after, len(lines)):
            if s_re.search(lines[i].text):
                out = []
                for j in range(i + 1, min(len(lines), i + 1 + max_lines)):
                    if e_re and e_re.search(lines[j].text):
                        break
                    out.append(lines[j])
                return i, out
        return -1, []

    # ---------- evidence ----------
    def locate(self, doc_id: str, page: int, needle: str):
        """Bounding boxes of `needle` on the page (for highlighting evidence)."""
        if not needle or doc_id not in self.paths or not str(self.paths[doc_id]).lower().endswith(".pdf"):
            return []
        try:
            return self.pdf(doc_id)[page - 1].search_for(str(needle).strip())
        except Exception:
            return []

    @lru_cache(maxsize=256)
    def render_evidence(self, doc_id: str, page: int, needle: str = "", zoom: float = 1.6) -> bytes | None:
        """PNG of the page with the evidence value highlighted (yellow box)."""
        if doc_id not in self.paths or not str(self.paths[doc_id]).lower().endswith(".pdf"):
            return None
        doc = pymupdf.open(self.paths[doc_id])   # private copy: annotations must not leak
        pg = doc[page - 1]
        rects = pg.search_for(needle.strip()) if needle else []
        for r in rects[:6]:
            a = pg.add_rect_annot(r + (-3, -2, 3, 2))
            a.set_colors(stroke=(0.9, 0.1, 0.1), fill=(1, 0.93, 0.2))
            a.set_opacity(0.45)
            a.update()
        clip = None
        if rects:
            r0 = rects[0]
            pr = pg.rect
            top = max(pr.y0, r0.y0 - 170)
            clip = pymupdf.Rect(pr.x0, top, pr.x1, min(pr.y1, top + 380))
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
        return pix.tobytes("png")

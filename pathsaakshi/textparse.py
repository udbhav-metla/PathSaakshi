"""Generic parsers for the 'one cell per line' text that PDF tables produce.

PDF text extraction of DPR tables yields one cell per line, e.g.
    35 / 33+330 / - / VR / T-Junction / At Grade
These helpers rebuild rows and key-value pairs from that stream without
needing table borders, so they work on any schedule laid out this way.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import chainage as ch
from .corpus import Line

SERIAL_RE = re.compile(r"^(\d{1,3})\.?$")
NUM_RE = re.compile(r"^-?\d+(?:,\d{3})*(?:\.\d+)?$")


def num(text) -> float | None:
    if text is None:
        return None
    m = re.search(r"-?\d+(?:,\d{3})*(?:\.\d+)?", str(text))
    return float(m.group(0).replace(",", "")) if m else None


@dataclass
class Row:
    serial: int
    page: int
    chainages: list[float]
    raw_chainages: list[str]
    cells: list[str] = field(default_factory=list)   # remaining cells after chainages

    @property
    def text(self) -> str:
        return " | ".join(self.cells)


def rows_by_serial(lines: list[Line], n_ch: int = 1, max_cells: int = 14) -> list[Row]:
    """Rows that begin with a serial number followed by `n_ch` chainage cells."""
    rows: list[Row] = []
    i = 0
    while i < len(lines):
        m = SERIAL_RE.match(lines[i].text)
        if m and i + n_ch < len(lines):
            chs, raws = [], []
            ok = True
            for k in range(1, n_ch + 1):
                t = lines[i + k].text
                v = ch.parse(t)
                if v is None or not re.match(r"^\s*(km\s*)?\d{1,3}\s*[+/]\s*\d{3}", t, re.I):
                    ok = False
                    break
                chs.append(v)
                raws.append(ch.CH_RE.search(t).group(0).strip())
            if ok:
                cells = []
                first_rest = ch.CH_RE.sub("", lines[i + n_ch].text, count=1).strip()
                if first_rest:
                    cells.append(first_rest)
                j = i + n_ch + 1
                while j < len(lines) and len(cells) < max_cells:
                    t = lines[j].text
                    if SERIAL_RE.match(t) and j + 1 < len(lines) and ch.is_chainage(lines[j + 1].text.split(" ")[0]):
                        break
                    if t.lower().startswith(("national highways authority", "upgradation of existing",
                                             "design ch.", "consultancy services", "draft detailed")):
                        j += 1
                        continue
                    cells.append(t)
                    j += 1
                rows.append(Row(int(m.group(1)), lines[i].page, chs, raws, cells))
                i = j
                continue
        i += 1
    return rows


def find_label(lines: list[Line], label: str, start: int = 0, end: int | None = None) -> int:
    """Index of the line where `label` (regex) matches, also trying the line
    joined with its successor (labels often wrap: 'Vehicular' / 'Underpass')."""
    r = re.compile(label, re.I)
    end = len(lines) if end is None else min(end, len(lines))
    for i in range(start, end):
        if "....." in lines[i].text:      # table-of-contents entry, not the table itself
            continue
        joined = lines[i].text + (" " + lines[i + 1].text if i + 1 < len(lines) else "")
        if r.search(lines[i].text) or r.search(joined) and not r.search(lines[i + 1].text if i + 1 < len(lines) else ""):
            return i
    return -1


def values_after(lines: list[Line], idx: int, n: int = 1, window: int = 6,
                 pattern: str = r"^(-|\d+(?:\.\d+)?)\b") -> list[tuple[str, Line]]:
    """The next `n` value-looking cells after line `idx` ('-' counts as nil)."""
    out = []
    r = re.compile(pattern)
    for j in range(idx + 1, min(len(lines), idx + 1 + window)):
        if r.match(lines[j].text):
            out.append((lines[j].text, lines[j]))
            if len(out) == n:
                break
    return out

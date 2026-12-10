"""Chainage (linear reference) helpers.

Indian highway documents write the same location in many ways:
  "12+340", "km 14/250", "12+340.00m", "Ch. 48+120", "61.500".
Everything in PathSaakshi is normalised to metres along the corridor so that
facts from different documents can be compared on one axis.
"""
from __future__ import annotations

import re

# 12+340   116 + 670.00m   km 14/250
CH_RE = re.compile(r"(?<![\d.])(\d{1,3})\s*[+/]\s*(\d{3}(?:\.\d+)?)\s*m?(?![\d])")


def parse(text: str) -> float | None:
    """Return the first chainage in `text` as metres, or None."""
    if text is None:
        return None
    m = CH_RE.search(str(text))
    if not m:
        return None
    return int(m.group(1)) * 1000 + float(m.group(2))


def find_all(text: str) -> list[tuple[float, str]]:
    return [(int(m.group(1)) * 1000 + float(m.group(2)), m.group(0).strip())
            for m in CH_RE.finditer(text or "")]


def is_chainage(text: str) -> bool:
    """True when the whole token is a chainage like '33+330'."""
    return bool(re.fullmatch(r"\s*(km\s*)?\d{1,3}\s*[+/]\s*\d{3}(\.\d+)?\s*m?\s*", str(text or ""), re.I))


def fmt(metres: float | None) -> str:
    if metres is None:
        return "-"
    km = int(metres // 1000)
    m = metres - km * 1000
    return f"{km}+{m:06.2f}".rstrip("0").rstrip(".") if m % 1 else f"{km}+{int(round(m)):03d}"

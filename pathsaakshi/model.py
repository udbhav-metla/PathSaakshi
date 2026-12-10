"""Core data model: Claims (what a document says) and Findings (what we flag).

Design principle - "no evidence, no finding":
  * A Claim is a single value stated in a source document, always carrying
    its exact location (document, page, table/section, the raw text).
  * A Finding is produced only by deterministic rules that compare Claims.
    Every Finding therefore cites at least one Claim, i.e. real evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

SEVERITIES = ["Critical", "Major", "Minor", "Advisory"]


@dataclass
class Claim:
    key: str                     # canonical parameter, e.g. "count.minor_bridge.proposed"
    value: Any                   # normalised value (number / str)
    doc: str                     # short document id, e.g. "SCH-A"
    page: int | None = None      # 1-based page (PDF) or None
    locator: str = ""            # table / section / sheet!cell
    raw: str = ""                # the text exactly as found (used to highlight evidence)
    unit: str = ""
    chainage_from: float | None = None
    chainage_to: float | None = None
    note: str = ""

    def cite(self) -> str:
        loc = f"{self.doc}"
        if self.page:
            loc += f" p.{self.page}"
        if self.locator:
            loc += f" [{self.locator}]"
        return loc

    def to_dict(self):
        return asdict(self)


@dataclass
class Finding:
    rule_id: str
    title: str
    severity: str                         # Critical / Major / Minor / Advisory
    category: str                         # e.g. "Cross-document consistency"
    description: str                      # what is wrong, with the values
    evidence: list[Claim] = field(default_factory=list)
    requirement: str = ""                 # code clause / internal rule relied upon
    action: str = ""                      # suggested compliance action
    chainage_from: float | None = None
    chainage_to: float | None = None
    confidence: float = 0.9               # extraction confidence 0..1
    status: str = "Pending officer review"  # machine findings are never final
    id: str = ""

    def to_dict(self):
        d = asdict(self)
        d["evidence"] = [c.to_dict() for c in self.evidence]
        return d

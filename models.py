from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class Level(str, Enum):
    INFO = "INFO"
    WARN = "WARN"
    FAIL = "FAIL"


class Status(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    NA = "N/A"
    ERROR = "ERROR"  # the rule itself crashed - needs a human look


# Values accepted by the "Review Status" drop-down in the checklist workbook.
EXCEL_STATUS = {
    Status.PASS: "Compliant",
    Status.WARN: "Partially Compliant",
    Status.FAIL: "Non-Compliant",
    Status.NA: "Not Applicable",
    Status.ERROR: "Not Reviewed",
}


@dataclass
class Finding:
    message: str
    line: Optional[int] = None
    level: Level = Level.FAIL

    def __str__(self) -> str:
        where = f"L{self.line}: " if self.line else ""
        return f"[{self.level.value}] {where}{self.message}"


@dataclass
class RuleResult:
    rule_id: int
    title: str
    status: Status
    findings: List[Finding] = field(default_factory=list)
    note: str = ""


@dataclass
class ScriptReport:
    path: str
    results: List[RuleResult]
    source: str = ""   # script text, used by the HTML report to show offending lines

    @property
    def non_compliant(self) -> bool:
        return any(r.status in (Status.FAIL, Status.WARN, Status.ERROR) for r in self.results)

    @property
    def failed(self) -> bool:
        return any(r.status in (Status.FAIL, Status.ERROR) for r in self.results)

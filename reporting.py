from __future__ import annotations

import json
from typing import List

from .models import Finding, ScriptReport, Status

ICON = {Status.PASS: "PASS ", Status.WARN: "WARN ", Status.FAIL: "FAIL ", Status.NA: "N/A  ", Status.ERROR: "ERROR"}


def limit(findings: List[Finding], cap: int) -> List[str]:
    lines = [str(f) for f in findings[:cap]]
    if len(findings) > cap:
        lines.append(f"... and {len(findings) - cap} more")
    return lines


def to_text(report: ScriptReport, cap: int = 25) -> str:
    out = [f"== {report.path}"]
    for r in report.results:
        out.append(f"  [{ICON[r.status]}] #{r.rule_id:<3} {r.title}")
        if r.note:
            out.append(f"           {r.note}")
        for ln in limit(r.findings, cap):
            out.append(f"           {ln}")
    counts = {}
    for r in report.results:
        counts[r.status.value] = counts.get(r.status.value, 0) + 1
    out.append("  Summary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return "\n".join(out)


def to_dict(report: ScriptReport) -> dict:
    return {
        "script": report.path,
        "results": [
            {
                "id": r.rule_id,
                "title": r.title,
                "status": r.status.value,
                "note": r.note,
                "findings": [{"line": f.line, "level": f.level.value, "message": f.message} for f in r.findings],
            }
            for r in report.results
        ],
    }


def to_json(reports: List[ScriptReport]) -> str:
    return json.dumps([to_dict(r) for r in reports], indent=2)

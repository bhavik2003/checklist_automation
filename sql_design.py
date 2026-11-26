"""Rule 6 - avoid SELECT *."""
from __future__ import annotations

import re
from typing import List

from ..models import Finding, Level
from ..script import ScriptContext
from . import rule

_QUAL = r'(?:[\w$#{}"]+\.)?'
# SELECT [DISTINCT|ALL|TOP n [PERCENT]] [alias.]*
SEL_STAR = re.compile(
    r"\bSEL(?:ECT)?\b(?:\s+(?:DISTINCT|ALL|TOP\s+\d+(?:\s+PERCENT)?))*\s+%s\*" % _QUAL, re.I)
# ... , [alias.]*  followed by ',' or FROM
LIST_STAR = re.compile(r",\s*%s\*\s*(?=,|\bFROM\b)" % _QUAL, re.I)
EXISTS_PREFIX = re.compile(r"\bEXISTS\s*\(\s*$", re.I)


@rule(6, "Avoid SELECT *; name the required columns")
def check_select_star(ctx: ScriptContext) -> List[Finding]:
    findings: List[Finding] = []
    seen = set()
    for stmt in ctx.statements:
        if stmt.kind != "sql":
            continue
        for rx in (SEL_STAR, LIST_STAR):
            for m in rx.finditer(stmt.text):
                if EXISTS_PREFIX.search(stmt.text[:m.start()]):   # EXISTS (SELECT * ...) is fine
                    continue
                line = ctx.line_of(stmt.start + _offset_in_stmt(ctx, stmt, m.start()))
                if line in seen:
                    continue
                seen.add(line)
                findings.append(Finding("SELECT * used; list only the columns you need", line, Level.FAIL))
    return findings


def _offset_in_stmt(ctx: ScriptContext, stmt, text_pos: int) -> int:
    """stmt.text is stripped; map its index back to an offset from stmt.start."""
    segment = ctx.masked[stmt.start:stmt.end]
    lead = len(segment) - len(segment.lstrip())
    return lead + text_pos

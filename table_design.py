"""Rules 9 (SET/MULTISET), 35 (indexes on volatile/derived tables), 36 (drop temp tables)."""
from __future__ import annotations

import re
from typing import List

from .. import teradata as td
from ..models import Finding, Level
from ..script import NotApplicable, ScriptContext
from . import rule


@rule(9, "Declare SET or MULTISET explicitly on every CREATE TABLE")
def check_set_multiset(ctx: ScriptContext) -> List[Finding]:
    if not ctx.creates:
        raise NotApplicable("No CREATE TABLE statements in the script")
    findings: List[Finding] = []
    for c in ctx.creates:
        line = c.stmt.line
        if c.set_type is None:
            findings.append(Finding(
                f"{c.name}: table type not declared. Teradata then defaults to SET (BTET mode) or "
                "MULTISET (ANSI mode); state SET or MULTISET explicitly", line, Level.FAIL))
        elif c.set_type == "SET":
            findings.append(Finding(
                f"{c.name}: SET table (rejects duplicate rows, costs extra on load) - confirm "
                "duplicate elimination is a business requirement", line, Level.INFO))
    return findings


@rule(35, "Define a suitable index on volatile / derived (CTAS) tables")
def check_temp_table_indexes(ctx: ScriptContext) -> List[Finding]:
    targets = [c for c in ctx.creates if c.kind in ("volatile", "gtt") or c.is_ctas]
    if not targets:
        raise NotApplicable("No volatile, global-temporary or CREATE TABLE AS tables in the script")
    findings: List[Finding] = []
    for c in targets:
        label = {"volatile": "Volatile table", "gtt": "Global temporary table"}.get(c.kind, "Derived (CTAS) table")
        if c.pi_cols:
            continue
        if c.no_pi:
            findings.append(Finding(f"{label} {c.name}: explicit NO PRIMARY INDEX - confirm a heap/staging "
                                    "table is intended", c.stmt.line, Level.WARN))
        else:
            findings.append(Finding(f"{label} {c.name}: no PRIMARY INDEX specified; Teradata will silently "
                                    "choose the first column", c.stmt.line, Level.FAIL))
    return findings


@rule(36, "Drop temporary / volatile tables once they are no longer needed")
def check_drop_temp_tables(ctx: ScriptContext) -> List[Finding]:
    temp_rx = re.compile(ctx.config.temp_table_regex)
    temps = [c for c in ctx.creates
             if c.kind == "volatile" or (c.kind == "permanent" and temp_rx.search(td.last_segment(c.name)))]
    if not temps:
        raise NotApplicable("No volatile or work/staging tables are created in the script")
    findings: List[Finding] = []
    for c in temps:
        drops = [d for d in ctx.drops if td.same_table(d.table, c.name) and d.stmt.index > c.stmt.index]
        if not drops:
            findings.append(Finding(f"{c.name} is created but never dropped after creation", c.stmt.line, Level.FAIL))
            continue
        drop = drops[-1]
        name_rx = re.compile(r"(?<![\w$.])%s(?![\w$])" % re.escape(td.last_segment(c.name)), re.I)
        for s in ctx.statements:
            if s.index > drop.stmt.index and name_rx.search(s.text) and not td.parse_drop(s):
                findings.append(Finding(f"{c.name} is referenced (line {s.line}) after being dropped "
                                        f"(line {drop.stmt.line})", s.line, Level.FAIL))
                break
    return findings

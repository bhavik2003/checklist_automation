"""Rules 27 (statistics coverage) and 37 (COLLECT STATISTICS present, after the load)."""
from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .. import teradata as td
from ..models import Finding, Level
from ..script import NotApplicable, ScriptContext
from . import rule


def _targets(ctx: ScriptContext) -> Dict[str, Tuple[str, "td.Load"]]:
    """Load targets that need statistics -> (display name, last load). Log/audit tables are skipped."""
    skip = re.compile(ctx.config.stats_exclude_regex)
    out: Dict[str, Tuple[str, td.Load]] = {}
    for ld in ctx.loads:
        if skip.search(td.last_segment(ld.table)):
            continue
        key = next((k for k in out if td.same_table(k, ld.table)), td.norm(ld.table))
        out[key] = (ld.table, ld)          # later loads overwrite -> last load wins
    return out


def _covered(cols: List[str], groups) -> bool:
    return frozenset(cols) in groups or all(frozenset([c]) in groups for c in cols)


@rule(37, "COLLECT STATISTICS is present for every loaded table, after the load step")
def check_stats_present(ctx: ScriptContext) -> List[Finding]:
    targets = _targets(ctx)
    if not targets:
        raise NotApplicable("The script does not load any table that needs statistics")
    findings: List[Finding] = []
    for key, (name, load) in targets.items():
        mine = [s for s in ctx.stats if td.same_table(s.table, name)]
        if not mine:
            findings.append(Finding(f"{name} is loaded (line {load.stmt.line}) but no COLLECT STATISTICS follows",
                                    load.stmt.line, Level.FAIL))
        elif not any(s.stmt.index > load.stmt.index for s in mine):
            findings.append(Finding(f"COLLECT STATISTICS on {name} (line {mine[-1].stmt.line}) runs before the "
                                    f"last load (line {load.stmt.line}); collect after loading",
                                    mine[-1].stmt.line, Level.FAIL))
    return findings


@rule(27, "Statistics cover the table's indexes and partition columns")
def check_stats_coverage(ctx: ScriptContext) -> List[Finding]:
    targets = _targets(ctx)
    if not targets:
        raise NotApplicable("The script does not load any table that needs statistics")
    findings: List[Finding] = []
    for key, (name, load) in targets.items():
        mine = [s for s in ctx.stats if td.same_table(s.table, name)]
        if not mine:
            findings.append(Finding(f"No statistics collected on {name}", load.stmt.line, Level.FAIL))
            continue
        groups = set()
        for s in mine:
            groups.update(s.groups)
        created = ctx.created(name)
        if not groups:
            if created:
                findings.append(Finding(f"{name}: COLLECT STATISTICS ON {name} without COLUMN/INDEX only "
                                        "refreshes existing statistics - none exist on a newly created table",
                                        mine[-1].stmt.line, Level.FAIL))
            continue
        if created and created.pi_cols and not _covered(created.pi_cols, groups):
            findings.append(Finding(f"{name}: no statistics on PRIMARY INDEX column(s) "
                                    f"({', '.join(created.pi_cols)})", mine[-1].stmt.line, Level.FAIL))
        if created and created.partitioned and not any("partition" in g for g in groups):
            findings.append(Finding(f"{name}: partitioned table has no COLLECT STATISTICS ON COLUMN (PARTITION)",
                                    mine[-1].stmt.line, Level.FAIL))
    return findings

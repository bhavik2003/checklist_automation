"""Parsers for the Teradata statements the rules care about."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from .sqltext import Statement

# table / database name, allowing ${PARAM} placeholders and "quoted" parts
NAME = r'[\w$#{}"]+(?:\.[\w$#{}"]+)*'

CREATE_RE = re.compile(
    r"^CREATE\s+(?:(?P<set>MULTISET|SET)\s+)?"
    r"(?:(?P<kind>VOLATILE|GLOBAL\s+TEMPORARY)\s+)?TABLE\s+(?P<name>%s)(?P<rest>.*)$" % NAME,
    re.I | re.S,
)
INSERT_RE = re.compile(r"^INS(?:ERT)?\s+(?:INTO\s+)?(?P<name>%s)" % NAME, re.I)
MERGE_RE = re.compile(r"^MERGE\s+INTO\s+(?P<name>%s)" % NAME, re.I)
DROP_RE = re.compile(r"^DROP\s+(?:VOLATILE\s+)?TABLE\s+(?P<name>%s)" % NAME, re.I)
STATS_RE = re.compile(r"^COLLECT\s+STAT(?:ISTICS|S)?\b(?P<body>.*)$", re.I | re.S)
ON_RE = re.compile(r"\bON\s+(?:TEMPORARY\s+)?(?P<name>%s)" % NAME, re.I)
GROUP_RE = re.compile(
    r"\b(?P<kind>COLUMN|INDEX)\b\s*(?:[A-Za-z_]\w*\s*)?\((?P<cols>(?:[^()]|\([^()]*\))*)\)", re.I
)
SINGLE_COL_RE = re.compile(r"\bCOLUMN\s+(?!\()([A-Za-z_]\w*)", re.I)
PI_RE = re.compile(
    r"(?:UNIQUE\s+)?PRIMARY\s+(?:AMP\s+)?INDEX\s*(?:[A-Za-z_]\w*\s*)?\(([^)]*)\)", re.I
)
NO_PI_RE = re.compile(r"\bNO\s+PRIMARY\s+INDEX\b", re.I)


def norm(name: str) -> str:
    return name.replace('"', "").strip().lower()


def same_table(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if a == b:
        return True
    sa, sb = a.split("."), b.split(".")
    return sa[-1] == sb[-1] and (len(sa) == 1 or len(sb) == 1)


def last_segment(name: str) -> str:
    return norm(name).split(".")[-1]


def _split_top(text: str) -> List[str]:
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [" ".join(p.split()).lower() for p in parts if p.strip()]


def _has_top_level_as(rest: str) -> bool:
    depth = 0
    for m in re.finditer(r"[()]|\bAS\b", rest, re.I):
        tok = m.group(0)
        if tok == "(":
            depth += 1
        elif tok == ")":
            depth -= 1
        elif depth == 0:
            return True
    return False


@dataclass
class CreateTable:
    stmt: Statement
    name: str
    kind: str                    # 'permanent' | 'volatile' | 'gtt'
    set_type: Optional[str]      # 'SET' | 'MULTISET' | None (not stated)
    is_ctas: bool
    with_data: Optional[bool]
    pi_cols: Optional[List[str]]
    no_pi: bool
    partitioned: bool


@dataclass
class Load:
    stmt: Statement
    table: str


@dataclass
class StatsStmt:
    stmt: Statement
    table: str
    groups: List[frozenset] = field(default_factory=list)  # column/index groups, lower-case

    @property
    def bare(self) -> bool:
        return not self.groups


@dataclass
class Drop:
    stmt: Statement
    table: str


def parse_create(stmt: Statement) -> Optional[CreateTable]:
    m = CREATE_RE.match(stmt.text)
    if not m:
        return None
    kind_raw = (m.group("kind") or "").upper()
    kind = "volatile" if kind_raw == "VOLATILE" else "gtt" if kind_raw else "permanent"
    rest = m.group("rest")
    is_ctas = _has_top_level_as(rest)
    with_data: Optional[bool] = None
    if re.search(r"\bWITH\s+NO\s+DATA\b", rest, re.I):
        with_data = False
    elif re.search(r"\bWITH\s+DATA\b", rest, re.I):
        with_data = True
    pi = PI_RE.search(rest)
    return CreateTable(
        stmt=stmt,
        name=m.group("name"),
        kind=kind,
        set_type=(m.group("set") or "").upper() or None,
        is_ctas=is_ctas,
        with_data=with_data,
        pi_cols=_split_top(pi.group(1)) if pi else None,
        no_pi=bool(NO_PI_RE.search(rest)),
        partitioned=bool(re.search(r"\bPARTITION\s+BY\b", rest, re.I)),
    )


def parse_load(stmt: Statement) -> Optional[Load]:
    for rx in (INSERT_RE, MERGE_RE):
        m = rx.match(stmt.text)
        if m:
            return Load(stmt, m.group("name"))
    return None


def parse_stats(stmt: Statement) -> Optional[StatsStmt]:
    m = STATS_RE.match(stmt.text)
    if not m:
        return None
    body = m.group("body")
    on = ON_RE.search(body)
    if not on:
        return None
    groups = []
    for g in GROUP_RE.finditer(body):
        groups.append(frozenset(_split_top(g.group("cols"))))
    for g in SINGLE_COL_RE.finditer(body):
        groups.append(frozenset([g.group(1).lower()]))
    return StatsStmt(stmt, on.group("name"), groups)


def parse_drop(stmt: Statement) -> Optional[Drop]:
    m = DROP_RE.match(stmt.text)
    return Drop(stmt, m.group("name")) if m else None

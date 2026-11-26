from __future__ import annotations

from functools import cached_property
from typing import List, Optional

from . import teradata as td
from .config import Config
from .sqltext import Comment, Statement, make_line_lookup, scan, split_statements


class NotApplicable(Exception):
    """Raised by a rule when the script contains nothing the rule applies to."""


class ScriptContext:
    def __init__(self, raw: str, path: str = "<memory>", config: Optional[Config] = None):
        self.raw = raw
        self.path = path
        self.config = config or Config()
        self.line_of = make_line_lookup(raw)
        self.masked, self.nocomment, self.comments = scan(raw)
        self.statements: List[Statement] = split_statements(self.masked, self.line_of)

    # ---- comments --------------------------------------------------------
    @cached_property
    def block_comments(self) -> List[Comment]:
        return [c for c in self.comments if c.kind == "block"]

    @cached_property
    def line_comments(self) -> List[Comment]:
        return [c for c in self.comments if c.kind == "line"]

    @property
    def first_statement_start(self) -> int:
        return self.statements[0].start if self.statements else len(self.raw)

    # ---- parsed Teradata objects ----------------------------------------
    @cached_property
    def creates(self) -> List[td.CreateTable]:
        return [c for c in (td.parse_create(s) for s in self.statements) if c]

    @cached_property
    def loads(self) -> List[td.Load]:
        """Every statement that populates a table (INSERT / MERGE / CTAS ... WITH DATA)."""
        out: List[td.Load] = []
        for s in self.statements:
            ld = td.parse_load(s)
            if ld:
                out.append(ld)
                continue
            ct = td.parse_create(s)
            if ct and ct.is_ctas and ct.with_data is not False:
                out.append(td.Load(s, ct.name))
        return out

    @cached_property
    def stats(self) -> List[td.StatsStmt]:
        return [x for x in (td.parse_stats(s) for s in self.statements) if x]

    @cached_property
    def drops(self) -> List[td.Drop]:
        return [x for x in (td.parse_drop(s) for s in self.statements) if x]

    def created(self, table: str) -> Optional[td.CreateTable]:
        for c in self.creates:
            if td.same_table(c.name, table):
                return c
        return None

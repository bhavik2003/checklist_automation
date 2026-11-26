"""Rule registry. Each rule is a function(ctx) -> list[Finding]; it may raise NotApplicable."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List

from ..models import Finding
from ..script import ScriptContext


@dataclass
class RuleDef:
    rule_id: int          # matches the ID column in 'Coding Standards-TD'
    title: str
    func: Callable[[ScriptContext], List[Finding]]


REGISTRY: Dict[int, RuleDef] = {}


def rule(rule_id: int, title: str):
    def deco(func):
        if rule_id in REGISTRY:
            raise ValueError(f"Duplicate rule id {rule_id}")
        REGISTRY[rule_id] = RuleDef(rule_id, title, func)
        return func

    return deco


# import for side effects (registration)
from . import documentation, performance, security, sql_design, table_design  # noqa: E402,F401

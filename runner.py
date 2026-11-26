from __future__ import annotations

from typing import Iterable, Optional

from .config import Config
from .models import Level, RuleResult, ScriptReport, Status
from .rules import REGISTRY
from .script import NotApplicable, ScriptContext

# Checklist rows tagged "set-1" in the Reviewer Notes column of 'Coding Standards-TD'
SET_1 = (1, 3, 6, 9, 24, 27, 35, 36, 37)


def _read(path: str) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read()
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", b"", 0, 1, f"cannot decode {path}")


def review_text(text: str, path: str = "<memory>", config: Optional[Config] = None,
                rule_ids: Optional[Iterable[int]] = None) -> ScriptReport:
    cfg = config or Config()
    ids = list(rule_ids) if rule_ids is not None else list(SET_1)
    unknown = [i for i in ids if i not in REGISTRY]
    if unknown:
        raise ValueError(f"No automated rule for checklist ID(s): {unknown}")
    ctx = ScriptContext(text, path, cfg)
    results = []
    for rid in sorted(ids):
        rd = REGISTRY[rid]
        try:
            findings = rd.func(ctx)
        except NotApplicable as exc:
            results.append(RuleResult(rid, rd.title, Status.NA, [], str(exc)))
            continue
        except Exception as exc:  # a rule bug must not kill the whole review
            results.append(RuleResult(rid, rd.title, Status.ERROR, [], f"Rule crashed: {exc!r}"))
            continue
        if any(f.level == Level.FAIL for f in findings):
            status = Status.FAIL
        elif any(f.level == Level.WARN for f in findings):
            status = Status.WARN
        else:
            status = Status.PASS
        results.append(RuleResult(rid, rd.title, status, findings))
    return ScriptReport(path, results, text)


def review_file(path: str, config: Optional[Config] = None,
                rule_ids: Optional[Iterable[int]] = None) -> ScriptReport:
    return review_text(_read(path), path, config, rule_ids)

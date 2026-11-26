"""Rule 24 - parameterise credentials, user IDs and environment-specific values."""
from __future__ import annotations

import re
from typing import List

from ..models import Finding, Level
from ..script import ScriptContext
from . import rule

LOGON_RE = re.compile(r"^\.LOGON\s+(?P<arg>\S.*)$", re.I)
PWD_RE = re.compile(r"\b(?:password|passwd|pwd)\b\s*(?:=|:)\s*['\"]?(?P<val>[^\s'\";,)]+)", re.I)
IDENT_BY_RE = re.compile(r"\bIDENTIFIED\s+BY\s+['\"]?(?P<val>[^\s'\";,)]+)", re.I)
QUALIFIER_RE = re.compile(r'(?<![\w$.{}"])([A-Za-z_]\w*)\s*\.\s*(?=[A-Za-z_"*])')
DATABASE_RE = re.compile(r"^(?:DATABASE|SET\s+SESSION\s+DATABASE)\s+(?P<db>[\w$]+)", re.I)
IP_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")


def _is_placeholder(value: str) -> bool:
    return any(ch in value for ch in "${}:%<*?")


@rule(24, "No hard-coded credentials, user IDs, servers or environment-specific names")
def check_parameterised(ctx: ScriptContext) -> List[Finding]:
    cfg = ctx.config
    env_rx = re.compile(cfg.env_token_regex, re.I)
    findings: List[Finding] = []

    for s in ctx.statements:
        m = LOGON_RE.match(s.text)
        if m and not _is_placeholder(m.group("arg")):
            has_pwd = "," in m.group("arg")
            findings.append(Finding(
                ".LOGON contains literal " + ("server, user ID and password" if has_pwd else "server / user ID")
                + "; use variables or a protected logon file", s.line, Level.FAIL))
        m = DATABASE_RE.match(s.text)
        if m and env_rx.search(m.group("db")):
            findings.append(Finding(f"DATABASE {m.group('db')} hard-codes an environment; use a parameter",
                                    s.line, Level.FAIL))

    for rx in (PWD_RE, IDENT_BY_RE):
        for m in rx.finditer(ctx.nocomment):
            if not _is_placeholder(m.group("val")):
                findings.append(Finding("Password literal in script; never embed credentials",
                                        ctx.line_of(m.start()), Level.FAIL))

    if cfg.flag_hardcoded_ips:
        for m in IP_RE.finditer(ctx.nocomment):
            findings.append(Finding(f"Hard-coded IP address {m.group(0)}; move to configuration",
                                    ctx.line_of(m.start()), Level.FAIL))

    reported = set()
    for m in QUALIFIER_RE.finditer(ctx.masked):
        q = m.group(1)
        if env_rx.search(q.lower()) and (q.lower(), ctx.line_of(m.start())) not in reported:
            reported.add((q.lower(), ctx.line_of(m.start())))
            findings.append(Finding(f"Environment-specific database '{q}' is hard-coded; use a parameter "
                                    "such as ${P_DB}", ctx.line_of(m.start()), Level.FAIL))
    return findings

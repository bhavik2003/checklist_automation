"""Rule 1 (script header / change history) and Rule 3 (block comments with demand reference)."""
from __future__ import annotations

import re
from typing import List

from ..models import Finding, Level
from ..script import NotApplicable, ScriptContext
from . import rule

KEYWORDS = re.compile(r"\b(?:version|demand|epic|story|changed)\b", re.I)
PLACEHOLDER_TEAM = re.compile(r"team\s*/\s*spoc\s*name", re.I)


def _entries(ctx: ScriptContext):
    """Header entries = leading block comments containing 'Version'.
    A comment with several 'Version' lines is split into one entry per line."""
    out = []
    for c in ctx.block_comments:
        if c.start >= ctx.first_statement_start or not re.search(r"\bVersion\b", c.text, re.I):
            continue
        lines = [ln for ln in c.text.splitlines() if re.search(r"\bVersion\b", ln, re.I)]
        line_no = ctx.line_of(c.start)
        if len(lines) >= 2:
            for k, ln in enumerate(c.text.splitlines()):
                if re.search(r"\bVersion\b", ln, re.I):
                    out.append((line_no + k, ln))
        else:
            out.append((line_no, c.text))
    return out


def _has_team(text: str) -> bool:
    if re.search(r"\b(?:team|spoc)\s*[:=]\s*[^|\n/*]*[A-Za-z0-9]{2}", text, re.I):
        return True
    for seg in re.split(r"[|\n]", text):
        seg = seg.strip(" \t*-")
        if (len(re.sub(r"[^A-Za-z0-9]", "", seg)) >= 2 and not KEYWORDS.search(seg)
                and not PLACEHOLDER_TEAM.search(seg)):
            return True
    return False


@rule(1, "Script header with complete version history; change purposes tagged with Demand/Epic/Story")
def check_header(ctx: ScriptContext) -> List[Finding]:
    cfg = ctx.config
    d, e, s = cfg.demand_pattern, cfg.epic_pattern, cfg.story_pattern
    findings: List[Finding] = []

    entries = _entries(ctx)
    if not entries:
        return [Finding("No header comment with a version history found before the first statement "
                        "(expected: /* Team/SPOC | Version <x.y> | Demand: .. | Epic: .. | Story: .. | Changed: .. */)",
                        level=Level.FAIL)]

    header_epics, header_stories = set(), set()
    for line_no, text in entries:
        missing = []
        if not _has_team(text):
            missing.append("Team/SPOC")
        if not re.search(r"\bVersion\s*[:=]?\s*<?v?\d+(?:\.\d+)*>?", text, re.I):
            missing.append("Version number")
        if not re.search(d, text):
            missing.append("Demand ID")
        if not re.search(e, text):
            missing.append("Epic ID")
        if not re.search(s, text):
            missing.append("Story ID")
        if not re.search(cfg.date_pattern, text):
            missing.append("Changed date")
        if missing:
            findings.append(Finding("Header version entry is incomplete - missing: " + ", ".join(missing),
                                    line_no, Level.FAIL))
        header_epics.update(re.findall(e, text))
        header_stories.update(re.findall(s, text))

    # change-purpose comments in the body
    change_re = re.compile(
        r"Demand\s*:\s*(?P<d>%s)\s*[/|,;-]?\s*Epic\s*:\s*(?P<e>%s)\s*[/|,;-]?\s*Story\s*:\s*(?P<s>%s)"
        r"\s*[-:]?\s*(?P<h>\S.*)?$" % (d, e, s), re.I | re.S)
    seen_stories = set()
    for c in ctx.block_comments:
        is_header = c.start < ctx.first_statement_start and re.search(r"\bVersion\b", c.text, re.I)
        if is_header or not (re.search(e, c.text) or re.search(s, c.text)):
            continue
        line_no = ctx.line_of(c.start)
        m = change_re.search(c.text.strip())
        heading = (m.group("h") or "").strip() if m else ""
        if not m:
            findings.append(Finding("Change comment does not follow '/* Demand: <id> /Epic: <id> /Story: <id> "
                                    "<heading> */'", line_no, Level.FAIL))
            continue
        if len(heading) < 3 or re.fullmatch(r"<[^>]*>", heading):
            findings.append(Finding("Change comment has no purpose/heading after the Story ID",
                                    line_no, Level.FAIL))
        seen_stories.add(m.group("s"))
        if m.group("s") not in header_stories:
            findings.append(Finding(f"{m.group('s')} is used in a change comment but is not in the header "
                                    "version history", line_no, Level.WARN))
    for line_no, text in entries:
        for st in re.findall(s, text):
            if st not in seen_stories:
                findings.append(Finding(f"{st} is listed in the header but no change comment in the script "
                                        "states its purpose", line_no, Level.FAIL))
    return findings


@rule(3, "Use /* */ block comments that carry the demand reference")
def check_block_comments(ctx: ScriptContext) -> List[Finding]:
    cfg = ctx.config
    findings: List[Finding] = []
    if not ctx.comments:
        return [Finding("Script has no comments; add /* */ block comments with the demand reference",
                        level=Level.FAIL)]
    for c in ctx.block_comments:
        line_no = ctx.line_of(c.start)
        if not c.closed:
            findings.append(Finding("Block comment is never closed (missing */)", line_no, Level.FAIL))
        elif cfg.comments_require_demand and not re.search(cfg.demand_pattern, c.text):
            findings.append(Finding("Block comment has no demand reference "
                                    f"(pattern {cfg.demand_pattern})", line_no, Level.FAIL))
    if not cfg.allow_line_comments:
        for c in ctx.line_comments:
            findings.append(Finding("'--' line comment used; standard requires /* */ block comments",
                                    ctx.line_of(c.start), Level.FAIL))
    return findings

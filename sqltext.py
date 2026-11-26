"""Tiny Teradata/BTEQ-aware scanner: comments, string masking and statement splitting."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import List


@dataclass
class Comment:
    kind: str          # 'block' | 'line'
    text: str
    start: int
    end: int
    closed: bool = True


@dataclass
class Statement:
    index: int
    kind: str          # 'sql' | 'bteq'
    text: str          # masked text (comments blanked, string contents blanked)
    start: int
    end: int
    line: int


def _blank(chars: List[str], start: int, end: int) -> None:
    for k in range(start, end):
        if chars[k] != "\n":
            chars[k] = " "


def scan(raw: str):
    """Return (masked, nocomment, comments).

    masked     - comments and string *contents* replaced by spaces (offsets preserved)
    nocomment  - only comments replaced by spaces (string literals intact)
    """
    n = len(raw)
    masked = list(raw)
    nocomment = list(raw)
    comments: List[Comment] = []
    i = 0
    while i < n:
        c = raw[i]
        nx = raw[i + 1] if i + 1 < n else ""
        if c == "/" and nx == "*":
            j = raw.find("*/", i + 2)
            closed = j != -1
            end = j + 2 if closed else n
            comments.append(Comment("block", raw[i + 2:(j if closed else n)], i, end, closed))
            _blank(masked, i, end)
            _blank(nocomment, i, end)
            i = end
        elif c == "-" and nx == "-":
            j = raw.find("\n", i)
            end = n if j == -1 else j
            comments.append(Comment("line", raw[i + 2:end], i, end))
            _blank(masked, i, end)
            _blank(nocomment, i, end)
            i = end
        elif c == "'":
            j = i + 1
            while j < n:
                if raw[j] == "'":
                    if j + 1 < n and raw[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            end = min(j + 1, n)
            _blank(masked, i + 1, max(i + 1, end - 1))
            i = end
        elif c == '"':
            j = raw.find('"', i + 1)
            i = n if j == -1 else j + 1
        else:
            i += 1
    return "".join(masked), "".join(nocomment), comments


def split_statements(masked: str, line_of) -> List[Statement]:
    stmts: List[Statement] = []
    n = len(masked)
    i = 0
    while i < n:
        while i < n and masked[i].isspace():
            i += 1
        if i >= n:
            break
        start = i
        if masked[i] == "." and i + 1 < n and masked[i + 1].isalpha():
            # BTEQ dot-command: runs to end of line
            j = masked.find("\n", i)
            end = n if j == -1 else j
            text = masked[i:end].strip().rstrip(";").strip()
            stmts.append(Statement(len(stmts), "bteq", text, start, end, line_of(start)))
            i = end
            continue
        j = masked.find(";", i)
        end = n if j == -1 else j
        text = masked[i:end].strip()
        if text:
            stmts.append(Statement(len(stmts), "sql", text, start, end, line_of(start)))
        i = end + 1
    return stmts


def make_line_lookup(raw: str):
    newlines = [k for k, ch in enumerate(raw) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect_right(newlines, offset - 1) + 1

    return line_of

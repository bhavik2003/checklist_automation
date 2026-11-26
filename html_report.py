"""Self-contained HTML report: summary tiles, script x rule heatmap, offending source lines."""
from __future__ import annotations

import re
from datetime import datetime
from html import escape
from typing import Dict, List

from .models import Level, RuleResult, ScriptReport, Status

CSS = """
:root{--bg:#fff;--fg:#1f1f1e;--muted:#6b6a65;--line:#e3e1da;--tile:#f4f3ee;
--pass-bg:#EAF3DE;--pass-fg:#27500A;--warn-bg:#FAEEDA;--warn-fg:#633806;
--fail-bg:#FCEBEB;--fail-fg:#791F1F;--na-bg:#F1EFE8;--na-fg:#444441;--hit:#FCEBEB}
@media (prefers-color-scheme:dark){:root{--bg:#1c1c1b;--fg:#ececea;--muted:#a3a29c;--line:#3a3a38;--tile:#262625;
--pass-bg:#27500A;--pass-fg:#EAF3DE;--warn-bg:#633806;--warn-fg:#FAEEDA;
--fail-bg:#791F1F;--fail-fg:#FCEBEB;--na-bg:#444441;--na-fg:#F1EFE8;--hit:#4a2323}}
*{box-sizing:border-box}
body{margin:0;padding:24px;background:var(--bg);color:var(--fg);font:15px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto}
h1{font-size:22px;font-weight:500;margin:0 0 4px}
h2{font-size:18px;font-weight:500;margin:32px 0 8px;font-family:ui-monospace,Consolas,monospace;word-break:break-all}
.meta{color:var(--muted);font-size:13px;margin:0 0 16px}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:0 0 16px}
.tile{background:var(--tile);border-radius:8px;padding:12px}
.tile small{display:block;color:var(--muted);font-size:13px}
.tile b{font-size:24px;font-weight:500}
.badge{display:inline-block;font-size:12px;padding:2px 10px;border-radius:8px;font-weight:500}
.PASS{background:var(--pass-bg);color:var(--pass-fg)}.WARN{background:var(--warn-bg);color:var(--warn-fg)}
.FAIL,.ERROR{background:var(--fail-bg);color:var(--fail-fg)}.NA{background:var(--na-bg);color:var(--na-fg)}
.card{border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:0 0 10px}
.card h3{font-size:14px;font-weight:500;margin:0 0 8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.code{font:12px/1.5 ui-monospace,Consolas,monospace;border:1px solid var(--line);border-radius:8px;overflow-x:auto;padding:2px 0}
.ln{display:flex;white-space:pre;min-width:max-content}.ln.hit{background:var(--hit)}
.n{width:44px;flex:none;text-align:right;padding-right:12px;color:var(--muted)}
.gap{color:var(--muted);padding-left:44px}
ul.msgs{margin:8px 0 0;padding-left:18px;font-size:13px;color:var(--muted)}
.note{font-size:13px;color:var(--muted);margin:0 0 6px}
.chips{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px;font-size:13px;color:var(--muted)}
table.heat{border-collapse:collapse;width:100%;font-size:13px;margin:0 0 8px}
.heat th,.heat td{border:1px solid var(--line);padding:4px 8px;text-align:center}
.heat td:first-child,.heat th:first-child{text-align:left;font-family:ui-monospace,Consolas,monospace}
.heat a{color:inherit}
.legend{font-size:12px;color:var(--muted);margin:0 0 8px}
"""

SYMBOL = {Status.PASS: "P", Status.WARN: "W", Status.FAIL: "F", Status.NA: "-", Status.ERROR: "E"}
CLASS = {Status.PASS: "PASS", Status.WARN: "WARN", Status.FAIL: "FAIL", Status.NA: "NA", Status.ERROR: "ERROR"}
LABEL = {Status.PASS: "PASS", Status.WARN: "WARN", Status.FAIL: "FAIL", Status.NA: "N/A", Status.ERROR: "ERROR"}


def mask_secrets(line: str) -> str:
    """Hide literal passwords so the report is safe to share. ${PLACEHOLDERS} are left visible."""
    def sub(prefix_group):
        def repl(m):
            val = m.group(2)
            return m.group(0) if any(c in val for c in "${}:") else m.group(1) + "*" * 8
        return repl

    line = re.sub(r"(?i)(\.LOGON\s+[^,\s]*,)([^\s;]+)", sub(1), line)
    line = re.sub(r"(?i)(\b(?:password|passwd|pwd)\b\s*[=:]\s*['\"]?)([^\s'\";,)]+)", sub(1), line)
    line = re.sub(r"(?i)(\bIDENTIFIED\s+BY\s+['\"]?)([^\s'\";,)]+)", sub(1), line)
    return line


def _snippet(lines: List[str], hits: List[int], context: int = 1) -> str:
    hit_set = set(hits)
    shown = set()
    for h in hits:
        shown.update(range(max(1, h - context), min(len(lines), h + context) + 1))
    out, prev = [], None
    for n in sorted(shown):
        if prev is not None and n > prev + 1:
            out.append('<div class="gap">&#8943;</div>')
        text = escape(mask_secrets(lines[n - 1].expandtabs(4)).rstrip()) or " "
        out.append(f'<div class="ln{" hit" if n in hit_set else ""}"><span class="n">{n}</span><span>{text}</span></div>')
        prev = n
    return '<div class="code">' + "".join(out) + "</div>" if out else ""


def _counts(results: List[RuleResult]) -> Dict[Status, int]:
    c = {s: 0 for s in Status}
    for r in results:
        c[r.status] += 1
    return c


def _tiles(c: Dict[Status, int]) -> str:
    items = [("Pass", c[Status.PASS]), ("Warn", c[Status.WARN]),
             ("Fail", c[Status.FAIL] + c[Status.ERROR]), ("N/A", c[Status.NA])]
    return '<div class="tiles">' + "".join(f'<div class="tile"><small>{k}</small><b>{v}</b></div>'
                                           for k, v in items) + "</div>"


def _card(r: RuleResult, lines: List[str], cap: int) -> str:
    cls = CLASS[r.status]
    parts = [f'<div class="card"><h3><span class="badge {cls}">{LABEL[r.status]}</span>'
             f'#{r.rule_id} {escape(r.title)}</h3>']
    if r.note:
        parts.append(f'<p class="note">{escape(r.note)}</p>')
    shown = r.findings[:cap]
    hits = sorted({f.line for f in shown if f.line and f.line <= len(lines)})
    if hits:
        parts.append(_snippet(lines, hits))
    if shown:
        parts.append('<ul class="msgs">' + "".join(
            f'<li>{"L%d: " % f.line if f.line else ""}{escape(f.message)}'
            f'{" (info)" if f.level == Level.INFO else ""}</li>' for f in shown) + "</ul>")
    if len(r.findings) > cap:
        parts.append(f'<p class="note">... and {len(r.findings) - cap} more</p>')
    parts.append("</div>")
    return "".join(parts)


def _script_section(idx: int, rep: ScriptReport, cap: int) -> str:
    lines = rep.source.splitlines()
    c = _counts(rep.results)
    out = [f'<h2 id="s{idx}">{escape(rep.path)}</h2>', _tiles(c)]
    chips = []
    for r in rep.results:
        if r.status in (Status.FAIL, Status.WARN, Status.ERROR) or r.findings:
            out.append(_card(r, lines, cap))
        else:
            tip = escape(r.note or r.title, quote=True)
            chips.append(f'<span class="badge {CLASS[r.status]}" title="{tip}">#{r.rule_id} {LABEL[r.status]}</span>')
    if chips:
        out.append('<div class="chips"><span>Passed / not applicable</span>' + "".join(chips) + "</div>")
    return "".join(out)


def _heatmap(reports: List[ScriptReport]) -> str:
    ids = sorted({r.rule_id for rep in reports for r in rep.results})
    head = "<tr><th>Script</th>" + "".join(f"<th>#{i}</th>" for i in ids) + "</tr>"
    rows = []
    for idx, rep in enumerate(reports):
        by = {r.rule_id: r for r in rep.results}
        cells = []
        for i in ids:
            r = by.get(i)
            cells.append(f'<td class="{CLASS[r.status]}" title="{LABEL[r.status]}">{SYMBOL[r.status]}</td>'
                         if r else "<td></td>")
        rows.append(f'<tr><td><a href="#s{idx}">{escape(rep.path)}</a></td>{"".join(cells)}</tr>')
    return ('<p class="legend">P = pass, W = warn, F = fail, - = not applicable, E = rule error</p>'
            f'<table class="heat">{head}{"".join(rows)}</table>')


def render_html(reports: List[ScriptReport], cap: int = 25) -> str:
    total = _counts([r for rep in reports for r in rep.results])
    ids = sorted({r.rule_id for rep in reports for r in rep.results})
    body = [
        "<h1>Teradata coding standards review</h1>",
        f'<p class="meta">Generated {datetime.now():%d-%b-%Y %H:%M} &middot; {len(reports)} script(s) '
        f'&middot; checklist IDs {", ".join(map(str, ids))}</p>',
        _tiles(total),
    ]
    if len(reports) > 1:
        body.append(_heatmap(reports))
    body += [_script_section(i, rep, cap) for i, rep in enumerate(reports)]
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>TD standards review</title><style>{CSS}</style></head><body><main>"
            + "".join(body) + "</main></body></html>")


def write_html_report(reports: List[ScriptReport], out_path: str, cap: int = 25) -> str:
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(render_html(reports, cap))
    return out_path

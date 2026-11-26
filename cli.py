from __future__ import annotations

import argparse
import os
import sys
from typing import List

from .config import Config
from .reporting import to_json, to_text
from .rules import REGISTRY
from .runner import SET_1, review_file


def _collect(paths: List[str], cfg: Config) -> List[str]:
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, names in os.walk(p):
                files += [os.path.join(root, n) for n in sorted(names)
                          if n.lower().endswith(tuple(cfg.script_extensions))]
        else:
            files.append(p)
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="td-review",
        description="Review Teradata SQL/BTEQ scripts against the 'Coding Standards-TD' checklist (Set-1).")
    ap.add_argument("paths", nargs="*", help="script files and/or folders")
    ap.add_argument("--rules", help="comma-separated checklist IDs (default: Set-1 = %s)"
                    % ",".join(map(str, SET_1)))
    ap.add_argument("--config", help="JSON file overriding defaults (ID patterns, temp-table regex, ...)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--template", help="checklist .xlsx; writes a filled copy per script")
    ap.add_argument("--out-dir", default=".", help="where filled checklists are written (default: .)")
    ap.add_argument("--html", metavar="FILE", help="write a self-contained HTML report (all scripts in one file)")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any rule is FAIL/ERROR (use in CI)")
    ap.add_argument("--list-rules", action="store_true", help="show automated rules and exit")
    args = ap.parse_args(argv)

    if args.list_rules:
        for rid in sorted(REGISTRY):
            print(f"{rid:>3}  {REGISTRY[rid].title}")
        return 0

    if not args.paths:
        ap.error("at least one script or folder is required")
    try:
        cfg = Config.from_file(args.config)
        ids = [int(x) for x in args.rules.split(",")] if args.rules else None
        files = _collect(args.paths, cfg)
        if not files:
            print("No scripts found.", file=sys.stderr)
            return 2
        reports = [review_file(f, cfg, ids) for f in files]
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(to_json(reports))
    else:
        print("\n\n".join(to_text(r, cfg.max_findings_per_rule) for r in reports))

    if args.html:
        from .html_report import write_html_report
        out_dir = os.path.dirname(os.path.abspath(args.html))
        os.makedirs(out_dir, exist_ok=True)
        write_html_report(reports, args.html, cfg.max_findings_per_rule)
        print(f"HTML report written: {args.html}", file=sys.stderr)

    if args.template:
        from .excel_report import write_filled_checklist
        os.makedirs(args.out_dir, exist_ok=True)
        for r in reports:
            base = os.path.splitext(os.path.basename(r.path))[0]
            out = os.path.join(args.out_dir, f"{base}_TD_review.xlsx")
            write_filled_checklist(r, args.template, out, cfg.max_findings_per_rule)
            print(f"Checklist written: {out}", file=sys.stderr)

    return 1 if args.strict and any(r.failed for r in reports) else 0

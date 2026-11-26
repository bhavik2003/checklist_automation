"""Fill a copy of the checklist workbook with the automated results (needs openpyxl)."""
from __future__ import annotations

import copy
import os
from datetime import datetime

from .models import EXCEL_STATUS, ScriptReport
from .reporting import limit

SHEET = "Coding Standards-TD"
HEADER_ROW = 3
AUTO_COL_TITLE = "Automated Findings"


def write_filled_checklist(report: ScriptReport, template: str, out_path: str, cap: int = 25) -> str:
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import Alignment
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("Excel output needs openpyxl:  pip install td-standards-checker[excel]") from exc

    wb = load_workbook(template)
    if SHEET not in wb.sheetnames:
        raise SystemExit(f"Sheet '{SHEET}' not found in {template}")
    ws = wb[SHEET]

    headers = {str(c.value).strip(): c.column for c in ws[HEADER_ROW] if c.value}
    id_col, status_col = headers["ID"], headers["Review Status"]
    auto_col = headers.get(AUTO_COL_TITLE) or ws.max_column + 1
    if AUTO_COL_TITLE not in headers:
        src = ws.cell(HEADER_ROW, status_col)
        dst = ws.cell(HEADER_ROW, auto_col, AUTO_COL_TITLE)
        dst._style = copy.copy(src._style)
        ws.column_dimensions[dst.column_letter].width = 70
    ws.cell(1, auto_col, f"Script: {os.path.basename(report.path)}  |  run {datetime.now():%d-%b-%Y %H:%M}")

    by_id = {r.rule_id: r for r in report.results}
    for row in range(HEADER_ROW + 1, ws.max_row + 1):
        rid = ws.cell(row, id_col).value
        if rid not in by_id:
            continue
        res = by_id[rid]
        ws.cell(row, status_col).value = EXCEL_STATUS[res.status]
        lines = limit(res.findings, cap)
        text = "\n".join(lines) if lines else (res.note or "No issues found by automated check")
        cell = ws.cell(row, auto_col, text)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell._style = copy.copy(ws.cell(row, headers["Reviewer Notes"])._style)
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(out_path)
    return out_path

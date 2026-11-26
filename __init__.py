"""Automated checks for the Teradata coding-standards checklist (Set-1)."""
from .config import Config
from .models import Finding, Level, RuleResult, ScriptReport, Status
from .runner import SET_1, review_file, review_text

__version__ = "0.2.0"
__all__ = [
    "Config", "Finding", "Level", "RuleResult", "ScriptReport", "Status",
    "SET_1", "review_file", "review_text",
]

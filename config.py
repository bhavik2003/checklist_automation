from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from typing import Optional


@dataclass
class Config:
    # ID formats used in headers / change comments (rules 1 and 3)
    demand_pattern: str = r"DMD-\d+"
    epic_pattern: str = r"EPIC-\d+"
    story_pattern: str = r"US-\d+"
    date_pattern: str = r"(?:\d{1,2}-[A-Za-z]{3}-\d{4}|\d{4}-\d{2}-\d{2})"

    # Rule 3
    allow_line_comments: bool = False        # True => '--' comments are tolerated
    comments_require_demand: bool = True     # every /* */ comment needs a demand id

    # Rule 36: tables that count as temporary besides VOLATILE ones (last name segment, lower-case)
    temp_table_regex: str = r"(?:^|_)(?:wrk|work|stg|stage|staging|tmp|temp)(?:_|$)"

    # Rule 24: tokens that mark a hard-coded environment inside a database qualifier
    env_token_regex: str = r"(?:^|_)(?:prod|prd|dev|uat|sit|qa|test)(?:_|$)"
    flag_hardcoded_ips: bool = True

    # Rules 27/37: load targets that do not need statistics (audit / log tables)
    stats_exclude_regex: str = r"(?:^|_)(?:log|audit|ctl|control|err|error|rej|reject)$"

    # Reporting
    max_findings_per_rule: int = 25
    script_extensions: tuple = (".sql", ".btq", ".bteq", ".td")

    @classmethod
    def from_file(cls, path: Optional[str]) -> "Config":
        if not path:
            return cls()
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"Unknown config keys: {sorted(unknown)}")
        if "script_extensions" in data:
            data["script_extensions"] = tuple(data["script_extensions"])
        return cls(**data)

    def to_dict(self) -> dict:
        return asdict(self)

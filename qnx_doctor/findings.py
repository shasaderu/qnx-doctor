"""Finding model shared by all analyzers."""
from __future__ import annotations

from dataclasses import asdict, dataclass

SEVERITIES = ("error", "warning", "info")


@dataclass
class Finding:
    rule: str          # e.g. "MK001"
    severity: str      # error | warning | info
    path: str          # project-relative path
    line: int          # 1-based, 0 = whole file
    message: str
    fix: str = ""      # concrete remediation hint

    def to_dict(self) -> dict:
        return asdict(self)

    def format(self) -> str:
        loc = f"{self.path}:{self.line}" if self.line else self.path
        out = f"{loc}: {self.severity}: [{self.rule}] {self.message}"
        if self.fix:
            out += f"\n    fix: {self.fix}"
        return out

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class QualityIssue(BaseModel):
    issue_type: str = Field(..., description="Category of the issue, e.g. 'null_values', 'duplicates'")
    column: str | None = Field(None, description="Affected column, if applicable")
    description: str = Field(..., description="Human-readable explanation of the issue")
    severity: Severity
    affected_rows: int = Field(..., ge=0)
    recommendation: str = Field(..., description="Suggested remediation step")


class QualityReport(BaseModel):
    table_name: str
    total_rows: int = Field(..., ge=0)
    issues: list[QualityIssue] = Field(default_factory=list)
    overall_score: float = Field(..., ge=0.0, le=100.0, description="Data quality score 0–100")
    summary: str
    source: str = Field(default="llm", description="'llm' or 'fallback'")

    @field_validator("overall_score")
    @classmethod
    def round_score(cls, v: float) -> float:
        return round(v, 2)

    @property
    def has_critical_issues(self) -> bool:
        return any(i.severity == Severity.CRITICAL for i in self.issues)


def parse_llm_response(raw: Any, table_name: str, total_rows: int) -> QualityReport:
    """Parse and validate LLM JSON output into a QualityReport."""
    if isinstance(raw, str):
        import json
        raw = json.loads(raw)

    raw.setdefault("table_name", table_name)
    raw.setdefault("total_rows", total_rows)
    return QualityReport.model_validate(raw)

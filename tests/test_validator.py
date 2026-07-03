import json
import pytest
from agent.validator import QualityReport, QualityIssue, Severity, parse_llm_response


VALID_PAYLOAD = {
    "table_name": "orders",
    "total_rows": 1000,
    "overall_score": 87.5,
    "summary": "Minor null issues found.",
    "issues": [
        {
            "issue_type": "null_values",
            "column": "email",
            "description": "5% null values",
            "severity": "medium",
            "affected_rows": 50,
            "recommendation": "Enforce NOT NULL on email column.",
        }
    ],
}


def test_parse_valid_dict():
    report = parse_llm_response(VALID_PAYLOAD, "orders", 1000)
    assert report.overall_score == 87.5
    assert len(report.issues) == 1
    assert report.issues[0].severity == Severity.MEDIUM


def test_parse_valid_json_string():
    report = parse_llm_response(json.dumps(VALID_PAYLOAD), "orders", 1000)
    assert report.table_name == "orders"


def test_score_clamped():
    bad = {**VALID_PAYLOAD, "overall_score": 110.0}
    with pytest.raises(Exception):
        parse_llm_response(bad, "orders", 1000)


def test_has_critical_issues():
    report = QualityReport(
        table_name="t",
        total_rows=10,
        overall_score=20.0,
        summary="bad",
        issues=[
            QualityIssue(
                issue_type="x",
                description="bad",
                severity=Severity.CRITICAL,
                affected_rows=10,
                recommendation="fix it",
            )
        ],
    )
    assert report.has_critical_issues


def test_no_critical_issues():
    report = QualityReport(
        table_name="t",
        total_rows=10,
        overall_score=90.0,
        summary="ok",
        issues=[],
    )
    assert not report.has_critical_issues

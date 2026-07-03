from unittest.mock import patch
from agent.snowflake_connector import TableProfile
from agent import fallback
from agent.validator import Severity


def _make_profile(**kwargs) -> TableProfile:
    defaults = dict(
        table_name="test_table",
        total_rows=100,
        columns=[
            {"name": "id", "type": "NUMBER", "null_count": 0, "null_pct": 0, "distinct_count": 100},
            {"name": "email", "type": "TEXT", "null_count": 20, "null_pct": 20, "distinct_count": 80},
        ],
        sample_rows=[],
        duplicate_count=0,
        stats={},
    )
    defaults.update(kwargs)
    return TableProfile(**defaults)


def test_fallback_detects_nulls():
    profile = _make_profile()
    report = fallback.run(profile)
    null_issues = [i for i in report.issues if i.issue_type == "null_values"]
    assert len(null_issues) == 1
    assert null_issues[0].column == "email"
    assert null_issues[0].severity == Severity.MEDIUM


def test_fallback_detects_duplicates():
    profile = _make_profile(duplicate_count=20)
    report = fallback.run(profile)
    dup_issues = [i for i in report.issues if i.issue_type == "duplicates"]
    assert len(dup_issues) == 1
    assert dup_issues[0].severity == Severity.HIGH


def test_fallback_score_decreases_with_issues():
    clean = _make_profile(
        columns=[
            {"name": "id", "type": "NUMBER", "null_count": 0, "null_pct": 0, "distinct_count": 100}
        ]
    )
    dirty = _make_profile(duplicate_count=15)
    assert fallback.run(clean).overall_score > fallback.run(dirty).overall_score


def test_fallback_source_label():
    profile = _make_profile()
    report = fallback.run(profile)
    assert report.source == "fallback"


def test_constant_column_detected():
    profile = _make_profile(
        columns=[
            {"name": "status", "type": "TEXT", "null_count": 0, "null_pct": 0, "distinct_count": 1}
        ]
    )
    report = fallback.run(profile)
    const_issues = [i for i in report.issues if i.issue_type == "constant_column"]
    assert len(const_issues) == 1

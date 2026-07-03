"""
Rule-based fallback that runs when both LLM attempts fail.
Produces a deterministic QualityReport from raw TableProfile stats.
"""
from __future__ import annotations

from agent.snowflake_connector import TableProfile
from agent.validator import QualityIssue, QualityReport, Severity

_NULL_THRESHOLDS = {Severity.LOW: 5, Severity.MEDIUM: 20, Severity.HIGH: 50}


def _null_severity(pct: float) -> Severity:
    if pct >= 50:
        return Severity.HIGH
    if pct >= 20:
        return Severity.MEDIUM
    return Severity.LOW


def run(profile: TableProfile) -> QualityReport:
    issues: list[QualityIssue] = []

    # 1. Null checks
    for col in profile.columns:
        pct = col["null_pct"]
        if pct > 0:
            sev = _null_severity(pct)
            issues.append(
                QualityIssue(
                    issue_type="null_values",
                    column=col["name"],
                    description=f"{pct}% of values are NULL",
                    severity=sev,
                    affected_rows=col["null_count"],
                    recommendation=f"Investigate upstream pipeline for column '{col['name']}'; consider NOT NULL constraint.",
                )
            )

    # 2. Duplicate rows
    if profile.duplicate_count > 0:
        dup_pct = profile.duplicate_count / profile.total_rows * 100 if profile.total_rows else 0
        issues.append(
            QualityIssue(
                issue_type="duplicates",
                column=None,
                description=f"{profile.duplicate_count} duplicate row groups detected ({dup_pct:.1f}%)",
                severity=Severity.HIGH if dup_pct > 10 else Severity.MEDIUM,
                affected_rows=profile.duplicate_count,
                recommendation="Add deduplication step in ingestion pipeline or enforce primary-key constraint.",
            )
        )

    # 3. Low-cardinality columns that look like they should be high-cardinality
    for col in profile.columns:
        if col["distinct_count"] == 1 and profile.total_rows > 10:
            issues.append(
                QualityIssue(
                    issue_type="constant_column",
                    column=col["name"],
                    description=f"Column '{col['name']}' has only 1 distinct value across {profile.total_rows} rows",
                    severity=Severity.MEDIUM,
                    affected_rows=profile.total_rows,
                    recommendation="Verify this column is intentional; it may indicate a broken ETL fill.",
                )
            )

    # 4. Outlier detection via stddev (simple 3-sigma rule)
    for col_name, s in profile.stats.items():
        if s["stddev"] and s["avg"] is not None and s["stddev"] > 0:
            upper = s["avg"] + 3 * s["stddev"]
            lower = s["avg"] - 3 * s["stddev"]
            if s["max"] > upper or s["min"] < lower:
                issues.append(
                    QualityIssue(
                        issue_type="outliers",
                        column=col_name,
                        description=f"Values outside 3-sigma range [{lower:.2f}, {upper:.2f}] detected (min={s['min']}, max={s['max']})",
                        severity=Severity.LOW,
                        affected_rows=0,
                        recommendation="Investigate extreme values; may indicate data entry errors or unit mismatches.",
                    )
                )

    # Score: start at 100, deduct per issue by severity
    deductions = {Severity.LOW: 2, Severity.MEDIUM: 8, Severity.HIGH: 20, Severity.CRITICAL: 40}
    score = max(0.0, 100.0 - sum(deductions[i.severity] for i in issues))

    return QualityReport(
        table_name=profile.table_name,
        total_rows=profile.total_rows,
        issues=issues,
        overall_score=score,
        summary=f"Rule-based analysis found {len(issues)} issue(s). Quality score: {score:.1f}/100.",
        source="fallback",
    )

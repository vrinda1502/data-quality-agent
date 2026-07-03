"""
Core LLM agent with a two-stage fallback chain:
  1. Primary call  — full profile context, structured JSON output
  2. Retry call    — simplified prompt if primary returns invalid output
  3. Deterministic — rule-based fallback if both LLM attempts fail
"""
from __future__ import annotations

import json
import logging
import os

import anthropic

from agent import fallback
from agent.snowflake_connector import TableProfile, profile_table
from agent.validator import QualityReport, parse_llm_response

logger = logging.getLogger(__name__)

_CLIENT = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
_MODEL = "claude-sonnet-4-6"

_SYSTEM_PROMPT = """\
You are a data quality expert. Analyze the provided Snowflake table profile and return a \
JSON object that exactly matches this schema — no extra keys, no markdown fences:

{
  "table_name": "<string>",
  "total_rows": <int>,
  "issues": [
    {
      "issue_type": "<string>",
      "column": "<string | null>",
      "description": "<string>",
      "severity": "<low|medium|high|critical>",
      "affected_rows": <int>,
      "recommendation": "<string>"
    }
  ],
  "overall_score": <float 0-100>,
  "summary": "<string>"
}
"""


def _build_user_message(profile: TableProfile) -> str:
    return json.dumps(
        {
            "table_name": profile.table_name,
            "total_rows": profile.total_rows,
            "columns": profile.columns,
            "duplicate_count": profile.duplicate_count,
            "numeric_stats": profile.stats,
            "sample_rows": profile.sample_rows[:5],
        },
        default=str,
        indent=2,
    )


def _call_llm(user_message: str, max_tokens: int = 2048) -> str:
    response = _CLIENT.messages.create(
        model=_MODEL,
        max_tokens=max_tokens,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return response.content[0].text.strip()


def _simplified_prompt(profile: TableProfile) -> str:
    """Stripped-down prompt used on retry — less data, same schema requirement."""
    null_summary = [
        f"{c['name']}: {c['null_pct']}% null"
        for c in profile.columns
        if c["null_pct"] > 0
    ]
    return (
        f"Table: {profile.table_name}, rows: {profile.total_rows}, "
        f"duplicates: {profile.duplicate_count}. "
        f"Null issues: {', '.join(null_summary) or 'none'}. "
        "Return the JSON quality report schema described in the system prompt."
    )


def check_quality(table_name: str) -> QualityReport:
    """
    Full pipeline:
      profile → primary LLM → (retry LLM on parse error) → deterministic fallback
    """
    profile = profile_table(table_name)

    # --- Primary LLM attempt ---
    try:
        raw = _call_llm(_build_user_message(profile))
        report = parse_llm_response(raw, table_name, profile.total_rows)
        report.source = "llm"
        logger.info("Primary LLM call succeeded for table '%s'", table_name)
        return report
    except Exception as primary_err:
        logger.warning("Primary LLM call failed for '%s': %s", table_name, primary_err)

    # --- Retry with simplified prompt ---
    try:
        raw = _call_llm(_simplified_prompt(profile), max_tokens=1024)
        report = parse_llm_response(raw, table_name, profile.total_rows)
        report.source = "llm"
        logger.info("Retry LLM call succeeded for table '%s'", table_name)
        return report
    except Exception as retry_err:
        logger.warning("Retry LLM call failed for '%s': %s", table_name, retry_err)

    # --- Deterministic rule-based fallback ---
    logger.info("Using rule-based fallback for table '%s'", table_name)
    return fallback.run(profile)

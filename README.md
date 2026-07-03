# Data Quality Agent

An LLM-powered data quality agent that connects to Snowflake, detects issues using Claude, returns structured JSON output, and falls back to deterministic rules when the LLM fails.

## Architecture

```
POST /check-quality
       │
       ▼
  profile_table()          ← Snowflake: null counts, duplicates, stats, sample rows
       │
       ▼
  Primary LLM call         ← Claude claude-sonnet-4-6, full profile context
       │ (parse error?)
       ▼
  Retry LLM call           ← Simplified prompt, same JSON schema
       │ (still fails?)
       ▼
  Rule-based fallback      ← Deterministic, always succeeds
       │
       ▼
  QualityReport (Pydantic) ← Validated structured output
```

## Quickstart

```bash
# 1. Clone and install
git clone https://github.com/YOUR_USERNAME/data-quality-agent.git
cd data-quality-agent
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Fill in ANTHROPIC_API_KEY and SNOWFLAKE_* vars in .env

# 3. Run the API
uvicorn agent.main:app --reload

# 4. Check a table
curl -X POST http://localhost:8000/check-quality \
  -H "Content-Type: application/json" \
  -d '{"table_name": "YOUR_TABLE"}'
```

## Run tests

```bash
pytest tests/ --cov=agent --cov-report=term-missing -v
```

## Docker

```bash
docker build -t data-quality-agent .
docker run -p 8000:8000 --env-file .env data-quality-agent
```

## API

### `POST /check-quality`

**Request**
```json
{ "table_name": "ORDERS" }
```

**Response**
```json
{
  "table_name": "ORDERS",
  "total_rows": 50000,
  "overall_score": 83.5,
  "summary": "Two medium-severity null issues found in email and phone columns.",
  "source": "llm",
  "issues": [
    {
      "issue_type": "null_values",
      "column": "email",
      "description": "12% of values are NULL",
      "severity": "medium",
      "affected_rows": 6000,
      "recommendation": "Enforce NOT NULL on email; backfill from user profile table."
    }
  ]
}
```

`source` is `"llm"` when Claude produced the output, `"fallback"` when the rule-based engine ran.

## Key patterns

| Pattern | Where |
|---|---|
| Structured output (Pydantic) | `agent/validator.py` |
| Fallback chain (LLM → retry → rules) | `agent/agent.py` |
| Snowflake profiling | `agent/snowflake_connector.py` |
| FastAPI endpoint | `agent/main.py` |
| CI/CD | `.github/workflows/ci.yml` |
| Containerization | `Dockerfile` |

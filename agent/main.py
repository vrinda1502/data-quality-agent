from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agent.agent import check_quality
from agent.validator import QualityReport

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

app = FastAPI(
    title="Data Quality Agent",
    description="LLM-powered data quality checks against Snowflake tables",
    version="1.0.0",
)


class CheckRequest(BaseModel):
    table_name: str


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/check-quality", response_model=QualityReport)
def check_quality_endpoint(req: CheckRequest) -> QualityReport:
    try:
        return check_quality(req.table_name)
    except EnvironmentError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")

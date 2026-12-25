import os
from functools import lru_cache

import anthropic
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import agent
from db import run_query
from guard import GuardError

app = FastAPI(title="verifin-sql")


class QueryRequest(BaseModel):
    sql: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@lru_cache
def get_client():
    return anthropic.Anthropic(timeout=20.0, max_retries=2)          # one client, reused for every request


def get_conn():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        yield conn                         # closed after the response is sent


@app.post("/query")
def query(req: QueryRequest, x_advisor_id: int = Header(...)):
    try:
        rows = run_query(x_advisor_id, req.sql)
    except GuardError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except psycopg.errors.InsufficientPrivilege:
        raise HTTPException(status_code=403, detail="permission denied")
    except psycopg.errors.QueryCanceled:
        raise HTTPException(status_code=504, detail="query timed out")
    except psycopg.ProgrammingError:
        raise HTTPException(status_code=400, detail="invalid query")
    return {"row_count": len(rows), "rows": rows}


@app.post("/ask")
def ask(req: AskRequest,
        x_advisor_id: int = Header(...),
        client=Depends(get_client),
        conn=Depends(get_conn)):
    try:
        result = agent.ask(conn, client, x_advisor_id, req.question)
    except anthropic.APITimeoutError:
        raise HTTPException(status_code=504, detail="model timed out")
    except anthropic.APIError:
        raise HTTPException(status_code=502, detail="model unavailable")
    if result["status"] == "blocked":
        if result["reason"] == "permission denied":
            raise HTTPException(status_code=403, detail="permission denied")
        raise HTTPException(status_code=400, detail="could not build a safe, valid query")
    return result                          # ok or abstained → 200


@app.get("/health")
def health():
    return {"status": "ok"}
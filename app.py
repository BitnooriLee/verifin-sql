import psycopg
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from db import run_query
from guard import GuardError

import os

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="DATABASE_URL is not set"
)

app = FastAPI(title="verifin-sql")


class QueryRequest(BaseModel):
    sql: str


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
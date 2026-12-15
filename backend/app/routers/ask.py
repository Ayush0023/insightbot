"""Ask questions (the agent), run your own SQL, and manage notebook cells."""
from __future__ import annotations

import csv
import io

import duckdb
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..agent.graph import SQLAgent
from ..charts import choose_chart
from ..config import get_settings
from ..datasets import get_store
from ..llm import get_llm
from ..notebook import get_notebook
from ..owner import get_owner
from .datasets import owned_meta
from ..schema_text import table_names
from ..sql_safety import UnsafeSQL, check_sql, run_query

router = APIRouter(prefix="/api", tags=["ask"])


class AskIn(BaseModel):
    dataset_id: str
    question: str = Field(min_length=2, max_length=500)
    use_context: bool = True


class SqlIn(BaseModel):
    dataset_id: str
    sql: str = Field(min_length=6, max_length=10_000)
    question: str = ""


class PinIn(BaseModel):
    pinned: bool


def run_agent(ds_id: str, question: str, use_context: bool = True, owner: str = "") -> dict:
    meta = owned_meta(ds_id, owner)
    history = get_notebook().history(ds_id) if use_context else []
    con = get_store().connect(ds_id)
    try:
        return SQLAgent(get_llm(), con).ask(question, meta, history)
    finally:
        con.close()


@router.post("/ask")
def ask(body: AskIn, owner: str = Depends(get_owner)):
    cell = run_agent(body.dataset_id, body.question, body.use_context, owner)
    return get_notebook().add(body.dataset_id, cell)


@router.post("/sql")
def run_sql(body: SqlIn, owner: str = Depends(get_owner)):
    """Run your own SQL (read-only, same safety checks as the agent). Saved as a notebook cell."""
    meta = owned_meta(body.dataset_id, owner)
    s = get_settings()
    question = body.question.strip() or "Custom SQL"
    cell = {"question": question, "mode": "manual", "provider": "you", "model": "", "attempts": 0,
            "assumptions": [], "notes": [], "followups": [], "report": [], "answer": ""}
    try:
        sql = check_sql(body.sql, table_names(meta))
    except UnsafeSQL as exc:
        raise HTTPException(400, str(exc)) from exc
    con = get_store().connect(body.dataset_id)
    try:
        result = run_query(con, sql, s.max_result_rows, s.query_timeout_seconds)
    except (duckdb.Error, TimeoutError) as exc:
        raise HTTPException(400, str(exc).split("\n\nLINE")[0]) from exc
    finally:
        con.close()
    cell.update({"status": "ok", "sql": sql, "result": result, "chart": choose_chart(result, question),
                 "answer": f"{result['row_count']} rows.",
                 "steps": [{"key": "run", "label": "Ran your SQL", "status": "done",
                            "detail": f"{result['row_count']} rows in {result['ms']} ms", "sql": sql}],
                 "ms": result["ms"], "error": None})
    return get_notebook().add(body.dataset_id, cell)


@router.get("/datasets/{ds_id}/cells")
def list_cells(ds_id: str, owner: str = Depends(get_owner)):
    owned_meta(ds_id, owner)
    return get_notebook().list(ds_id)


def _cell(cell_id: str, owner: str) -> dict:
    try:
        cell = get_notebook().get(cell_id)
    except KeyError:
        raise HTTPException(404, "Question not found") from None
    try:
        owned_meta(cell["dataset_id"], owner)
    except HTTPException:
        raise HTTPException(404, "Question not found") from None
    return cell


@router.post("/cells/{cell_id}/rerun")
def rerun(cell_id: str, owner: str = Depends(get_owner)):
    old = _cell(cell_id, owner)
    if old.get("mode") == "manual":
        raise HTTPException(400, "Edit and run custom SQL again instead.")
    cell = run_agent(old["dataset_id"], old["question"], use_context=False, owner=owner)
    return get_notebook().replace(cell_id, cell)


@router.patch("/cells/{cell_id}")
def pin(cell_id: str, body: PinIn, owner: str = Depends(get_owner)):
    _cell(cell_id, owner)
    return get_notebook().set_pinned(cell_id, body.pinned)


@router.delete("/cells/{cell_id}", status_code=204)
def delete_cell(cell_id: str, owner: str = Depends(get_owner)):
    _cell(cell_id, owner)
    get_notebook().delete(cell_id)


@router.get("/cells/{cell_id}/csv")
def cell_csv(cell_id: str, owner: str = Depends(get_owner)):
    cell = _cell(cell_id, owner)
    result = cell.get("result")
    if not result:
        raise HTTPException(400, "This question has no result table.")
    buf = io.StringIO()
    buf.write("﻿")  # so Excel opens Hindi/₹ text correctly
    w = csv.writer(buf)
    w.writerow([c["name"] for c in result["columns"]])
    w.writerows(result["rows"])
    name = "".join(ch if ch.isalnum() else "_" for ch in cell["question"])[:40].strip("_") or "result"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})

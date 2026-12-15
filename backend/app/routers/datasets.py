"""Upload, list, preview, rename and delete datasets; load the bundled samples."""
from __future__ import annotations

from pathlib import Path

import duckdb
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from ..config import get_settings
from ..datasets import DatasetError, get_store
from ..notebook import get_notebook
from ..sql_safety import run_query
from ..suggestions import suggest

router = APIRouter(prefix="/api", tags=["datasets"])
SAMPLES_DIR = Path(__file__).resolve().parent.parent.parent / "sample_data"
SAMPLES = {
    "sales": ("sales_2026.csv", "Electronics shop sales 2026", "1,248 orders: products, cities, prices, payment modes"),
    "students": ("students_marks.csv", "Class 10 marks", "70 students, 6 subjects, attendance"),
    "hr": ("company_hr.xlsx", "Company HR (Excel, 2 sheets)", "Employees + departments, for JOIN questions"),
}


class RenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def _meta_or_404(ds_id: str) -> dict:
    try:
        return get_store().get(ds_id)
    except KeyError:
        raise HTTPException(404, "Dataset not found") from None


def _with_extras(meta: dict) -> dict:
    counts = get_notebook().counts()
    return {**meta, "questions": counts.get(meta["id"], 0), "suggestions": suggest(meta)}


@router.get("/datasets")
def list_datasets():
    return [_with_extras(m) for m in get_store().list()]


@router.post("/datasets", status_code=201)
async def upload(file: UploadFile = File(...)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"File is larger than {get_settings().max_upload_mb} MB.")
    try:
        meta = get_store().create(file.filename or "data.csv", raw)
    except DatasetError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _with_extras(meta)


@router.get("/samples")
def list_samples():
    return [{"key": k, "file": f, "name": n, "description": d} for k, (f, n, d) in SAMPLES.items()]


@router.post("/samples/{key}", status_code=201)
def load_sample(key: str):
    if key not in SAMPLES:
        raise HTTPException(404, "Unknown sample")
    file, name, _ = SAMPLES[key]
    for m in get_store().list():
        if m.get("sample") == key:
            return _with_extras(m)
    meta = get_store().create(file, (SAMPLES_DIR / file).read_bytes(), display_name=name, sample=key)
    return _with_extras(meta)


@router.get("/datasets/{ds_id}")
def get_dataset(ds_id: str):
    return _with_extras(_meta_or_404(ds_id))


@router.patch("/datasets/{ds_id}")
def rename_dataset(ds_id: str, body: RenameIn):
    _meta_or_404(ds_id)
    return _with_extras(get_store().rename(ds_id, body.name))


@router.delete("/datasets/{ds_id}", status_code=204)
def delete_dataset(ds_id: str):
    _meta_or_404(ds_id)
    get_store().delete(ds_id)
    get_notebook().delete_dataset(ds_id)


@router.get("/datasets/{ds_id}/preview")
def preview(ds_id: str, table: str | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    meta = _meta_or_404(ds_id)
    names = [t["name"] for t in meta["tables"]]
    table = table or names[0]
    if table not in names:
        raise HTTPException(404, "Table not found")
    con = get_store().connect(ds_id)
    try:
        res = run_query(con, f'SELECT * FROM "{table}" LIMIT {limit} OFFSET {offset}', max_rows=limit)
    except duckdb.Error as exc:
        raise HTTPException(500, str(exc)) from exc
    finally:
        con.close()
    total = next(t["rows"] for t in meta["tables"] if t["name"] == table)
    return {**res, "table": table, "total_rows": total, "offset": offset}

"""Upload, list, preview, rename and delete datasets; load the bundled samples."""
from __future__ import annotations

from pathlib import Path

import duckdb
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from ..config import get_settings
from ..datasets import DatasetError, get_store
from ..notebook import get_notebook
from ..owner import get_owner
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


def owned_meta(ds_id: str, owner: str) -> dict:
    """The dataset's details, or 404 when it doesn't exist or belongs to another visitor."""
    try:
        meta = get_store().get(ds_id)
    except KeyError:
        raise HTTPException(404, "Dataset not found") from None
    if meta.get("owner", "") != owner:
        raise HTTPException(404, "Dataset not found")
    return meta


_meta_or_404 = owned_meta


def _with_extras(meta: dict) -> dict:
    counts = get_notebook().counts()
    return {**meta, "questions": counts.get(meta["id"], 0), "suggestions": suggest(meta)}


@router.get("/datasets")
def list_datasets(owner: str = Depends(get_owner)):
    return [_with_extras(m) for m in get_store().list() if m.get("owner", "") == owner]


@router.post("/datasets", status_code=201)
async def upload(file: UploadFile = File(...), owner: str = Depends(get_owner)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"File is larger than {get_settings().max_upload_mb} MB.")
    try:
        meta = get_store().create(file.filename or "data.csv", raw, owner=owner)
    except DatasetError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _with_extras(meta)


@router.get("/samples")
def list_samples():
    return [{"key": k, "file": f, "name": n, "description": d} for k, (f, n, d) in SAMPLES.items()]


@router.post("/samples/{key}", status_code=201)
def load_sample(key: str, owner: str = Depends(get_owner)):
    if key not in SAMPLES:
        raise HTTPException(404, "Unknown sample")
    file, name, _ = SAMPLES[key]
    for m in get_store().list():
        if m.get("sample") == key and m.get("owner", "") == owner:
            return _with_extras(m)
    meta = get_store().create(file, (SAMPLES_DIR / file).read_bytes(), display_name=name, sample=key, owner=owner)
    return _with_extras(meta)


@router.get("/datasets/{ds_id}")
def get_dataset(ds_id: str, owner: str = Depends(get_owner)):
    return _with_extras(_meta_or_404(ds_id, owner))


@router.patch("/datasets/{ds_id}")
def rename_dataset(ds_id: str, body: RenameIn, owner: str = Depends(get_owner)):
    _meta_or_404(ds_id, owner)
    return _with_extras(get_store().rename(ds_id, body.name))


@router.delete("/datasets/{ds_id}", status_code=204)
def delete_dataset(ds_id: str, owner: str = Depends(get_owner)):
    _meta_or_404(ds_id, owner)
    get_store().delete(ds_id)
    get_notebook().delete_dataset(ds_id)


@router.get("/datasets/{ds_id}/preview")
def preview(ds_id: str, table: str | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
            owner: str = Depends(get_owner)):
    meta = _meta_or_404(ds_id, owner)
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

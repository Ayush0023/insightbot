"""Uploaded files -> clean tables in a per-dataset DuckDB file.

Each dataset lives in data/datasets/<id>/ with:
  data.duckdb   the tables (one per CSV, one per Excel sheet)
  meta.json     names, column types, sample values, ranges (used in the AI prompt and the UI)

Queries always open the DuckDB file read-only with external access switched off,
so even a bad query can't change the data or read other files on the computer.
"""
from __future__ import annotations

import io
import json
import keyword
import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from .config import get_settings

SQL_RESERVED = {
    "select", "from", "where", "group", "order", "by", "limit", "table", "join", "on", "as", "and", "or", "not",
    "union", "all", "case", "when", "then", "else", "end", "date", "time", "year", "month", "day", "user", "values",
    "index", "key", "default", "check", "column", "primary", "having", "distinct", "in", "is", "null", "like",
}


class DatasetError(Exception):
    """A problem with an uploaded file, shown to the user as-is."""


def slugify(name: str, fallback: str = "col") -> str:
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip()).strip("_").lower()
    if not s:
        s = fallback
    if s[0].isdigit():
        s = f"{fallback}_{s}"
    if s in SQL_RESERVED or keyword.iskeyword(s):
        s = f"{s}_"
    return s[:60]


def clean_columns(cols: list) -> list[tuple[str, str]]:
    """Return (clean_name, original_name) pairs: snake_case, unique, SQL-friendly."""
    out: list[tuple[str, str]] = []
    seen: dict[str, int] = {}
    for i, c in enumerate(cols):
        original = "" if c is None or (isinstance(c, float) and pd.isna(c)) else str(c)
        if original.lower().startswith("unnamed:"):
            original = ""
        base = slugify(original, "col") if original else f"col_{i + 1}"
        name = base
        if name in seen:
            seen[base] += 1
            name = f"{base}_{seen[base]}"
        seen[name] = 1
        out.append((name, original or name))
    return out


_NUMERIC_JUNK = re.compile(r"[,\s₹$€£%]|rs\.?|inr", re.IGNORECASE)


def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    """Turn text columns that are really numbers ("1,200", "₹500") or dates into real types."""
    for col in df.columns:
        s = df[col]
        if s.dtype != object and not pd.api.types.is_string_dtype(s):
            continue
        non_null = s.dropna().astype(str).str.strip()
        non_null = non_null[non_null != ""]
        if non_null.empty:
            continue
        nums = pd.to_numeric(non_null.str.replace(_NUMERIC_JUNK, "", regex=True), errors="coerce")
        if nums.notna().mean() >= 0.95:
            cleaned = s.astype(str).str.strip().str.replace(_NUMERIC_JUNK, "", regex=True)
            df[col] = pd.to_numeric(cleaned.replace({"": None, "nan": None, "None": None}), errors="coerce")
            continue
        looks_date = non_null.str.contains(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|[A-Za-z]{3,9} \d{1,2},? \d{4}", regex=True)
        if looks_date.mean() >= 0.9:
            iso = non_null.str.match(r"^\d{4}-\d{1,2}-\d{1,2}")
            parsed = pd.to_datetime(s, errors="coerce", dayfirst=not bool(iso.mean() > 0.5), format="mixed")
            if parsed.notna().sum() >= 0.9 * len(non_null):
                valid = parsed.dropna()
                # Plain dates (no time part) are stored as DATE, so SQL shows 2026-11-05, not a timestamp.
                df[col] = parsed.dt.date.astype(object).where(parsed.notna(), None) if (valid == valid.dt.normalize()).all() else parsed
    return df


def read_upload(filename: str, raw: bytes) -> dict[str, pd.DataFrame]:
    """Read a CSV/TSV/Excel upload into {table_name: DataFrame}."""
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    frames: dict[str, pd.DataFrame] = {}
    stem = slugify(Path(filename).stem, "data")
    if ext in (".csv", ".tsv", ".txt"):
        last_err: Exception | None = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError as exc:
                last_err = exc
        else:
            raise DatasetError(f"Could not read the file's text encoding ({last_err}). Save it as UTF-8 CSV and try again.")
        sep = "\t" if ext == ".tsv" else None
        try:
            df = pd.read_csv(io.StringIO(text), sep=sep, engine="python", skip_blank_lines=True)
        except Exception as exc:  # pandas raises many types here
            raise DatasetError(f"This doesn't look like a valid CSV file: {exc}") from exc
        frames[stem] = df
    elif ext in (".xlsx", ".xlsm"):
        try:
            sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, engine="openpyxl")
        except Exception as exc:
            raise DatasetError(f"Could not open this Excel file: {exc}") from exc
        for sheet, df in sheets.items():
            if df.dropna(how="all").empty:
                continue
            name = slugify(sheet, "sheet") if len(sheets) > 1 else stem
            frames[name] = df
    elif ext == ".xls":
        raise DatasetError("Old .xls files aren't supported. Open it in Excel and 'Save As' .xlsx or .csv.")
    else:
        raise DatasetError("Please upload a .csv, .tsv or .xlsx file.")

    if not frames:
        raise DatasetError("The file has no data rows.")
    cleaned: dict[str, pd.DataFrame] = {}
    for name, df in frames.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty or len(df.columns) == 0:
            continue
        if len(df) > settings.max_rows_per_table:
            raise DatasetError(f"'{name}' has {len(df):,} rows; the limit is {settings.max_rows_per_table:,}.")
        pairs = clean_columns(list(df.columns))
        df.columns = [p[0] for p in pairs]
        df.attrs["original_names"] = {p[0]: p[1] for p in pairs}
        cleaned[name] = _coerce_types(df.reset_index(drop=True))
    if not cleaned:
        raise DatasetError("The file has no data rows.")
    return cleaned


def _kind(dtype: str) -> str:
    d = dtype.upper()
    if any(t in d for t in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL", "NUMERIC", "HUGEINT")):
        return "number"
    if "TIMESTAMP" in d or d == "DATE":
        return "date"
    if "BOOL" in d:
        return "bool"
    return "text"


def _profile_table(con: duckdb.DuckDBPyConnection, table: str, original: dict[str, str]) -> dict:
    cols = con.execute(f'DESCRIBE "{table}"').fetchall()
    rows = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    columns = []
    for name, dtype, *_ in cols:
        kind = _kind(dtype)
        q = f'"{name}"'
        info: dict = {"name": name, "original": original.get(name, name), "type": dtype, "kind": kind}
        info["nulls"] = con.execute(f'SELECT COUNT(*) FROM "{table}" WHERE {q} IS NULL').fetchone()[0]
        info["distinct"] = con.execute(f'SELECT COUNT(DISTINCT {q}) FROM "{table}"').fetchone()[0]
        if kind in ("number", "date"):
            lo, hi = con.execute(f'SELECT MIN({q}), MAX({q}) FROM "{table}"').fetchone()
            info["min"], info["max"] = _jsonable(lo), _jsonable(hi)
        if kind == "text":
            top = con.execute(
                f'SELECT {q}, COUNT(*) c FROM "{table}" WHERE {q} IS NOT NULL GROUP BY 1 ORDER BY c DESC, 1 LIMIT 12'
            ).fetchall()
            info["top_values"] = [str(v) for v, _ in top]
        else:
            sample = con.execute(f'SELECT DISTINCT {q} FROM "{table}" WHERE {q} IS NOT NULL LIMIT 3').fetchall()
            info["samples"] = [_jsonable(v[0]) for v in sample]
        columns.append(info)
    return {"name": table, "rows": rows, "columns": columns}


def _jsonable(v):
    if v is None:
        return None
    if isinstance(v, (int, str, bool)):
        return v
    if isinstance(v, float):
        return None if v != v else (int(v) if v.is_integer() else round(v, 6))
    if hasattr(v, "isoformat"):
        s = v.isoformat()
        return s[:10] if s.endswith("T00:00:00") or len(s) == 10 else s
    try:
        return float(v)
    except (TypeError, ValueError):
        return str(v)


class DatasetStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or Path(get_settings().data_dir) / "datasets")
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # ---- create -----------------------------------------------------------------------
    def create(self, filename: str, raw: bytes, display_name: str | None = None, sample: str | None = None,
               owner: str = "") -> dict:
        settings = get_settings()
        if len(raw) > settings.max_upload_mb * 1024 * 1024:
            raise DatasetError(f"File is larger than {settings.max_upload_mb} MB.")
        frames = read_upload(filename, raw)
        ds_id = uuid.uuid4().hex[:12]
        folder = self.root / ds_id
        folder.mkdir(parents=True)
        try:
            con = duckdb.connect(str(folder / "data.duckdb"))
            tables = []
            for name, df in frames.items():
                con.register("_upload", df)
                con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM _upload')
                con.unregister("_upload")
                tables.append(_profile_table(con, name, df.attrs.get("original_names", {})))
            con.close()
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        meta = {
            "id": ds_id,
            "name": display_name or Path(filename).name,
            "filename": Path(filename).name,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sample": sample,
            "owner": owner,
            "size_bytes": len(raw),
            "tables": tables,
        }
        (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta

    # ---- read -------------------------------------------------------------------------
    def _folder(self, ds_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{12}", ds_id or ""):
            raise KeyError(ds_id)
        folder = self.root / ds_id
        if not (folder / "meta.json").exists():
            raise KeyError(ds_id)
        return folder

    def get(self, ds_id: str) -> dict:
        return json.loads((self._folder(ds_id) / "meta.json").read_text(encoding="utf-8"))

    def list(self) -> list[dict]:
        items = []
        for meta_file in self.root.glob("*/meta.json"):
            try:
                items.append(json.loads(meta_file.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return sorted(items, key=lambda m: m.get("created_at", ""), reverse=True)

    def rename(self, ds_id: str, name: str) -> dict:
        folder = self._folder(ds_id)
        meta = self.get(ds_id)
        meta["name"] = name.strip()[:120] or meta["name"]
        (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta

    def delete(self, ds_id: str) -> None:
        folder = self._folder(ds_id)
        with self._lock:
            shutil.rmtree(folder)

    def connect(self, ds_id: str) -> duckdb.DuckDBPyConnection:
        """A read-only connection with file and network access disabled."""
        path = self._folder(ds_id) / "data.duckdb"
        con = duckdb.connect(str(path), read_only=True)
        try:
            con.execute("SET enable_external_access = false")
            con.execute("SET lock_configuration = true")
        except duckdb.InvalidInputException:
            # DuckDB shares one database instance per file inside a process; a second connection
            # finds the settings already locked. Make sure they really are what we want.
            pass
        locked = con.execute("SELECT current_setting('enable_external_access'), current_setting('lock_configuration')").fetchone()
        if locked[0] is not False or locked[1] is not True:
            con.close()
            raise RuntimeError("Could not lock the dataset connection to read-only mode.")
        return con


_store: DatasetStore | None = None


def get_store() -> DatasetStore:
    global _store
    if _store is None:
        _store = DatasetStore()
    return _store


def set_store(store: DatasetStore | None) -> None:
    global _store
    _store = store

import os
import sys
import tempfile
from datetime import date
from pathlib import Path

# Configure the app for tests BEFORE it is imported: temp data folder, offline LLM (tests plug in FakeLLM).
_TMP = tempfile.mkdtemp(prefix="insightbot-test-")
os.environ["DATA_DIR"] = _TMP
os.environ["LLM_PROVIDER"] = "offline"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app.datasets import DatasetStore, set_store  # noqa: E402
from app.llm import reset_llm_cache, set_llm_override  # noqa: E402
from app.notebook import Notebook, set_notebook  # noqa: E402

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
TODAY = date(2026, 12, 15)


@pytest.fixture(autouse=True)
def clean_state(tmp_path):
    store = DatasetStore(tmp_path / "datasets")
    set_store(store)
    set_notebook(Notebook(tmp_path / "nb.db"))
    set_llm_override(None)
    reset_llm_cache()
    yield
    set_llm_override(None)
    set_store(None)
    set_notebook(None)


@pytest.fixture
def store():
    from app.datasets import get_store
    return get_store()


def load_sample(store, name: str) -> dict:
    return store.create(name, (SAMPLES / name).read_bytes())


@pytest.fixture
def sales(store) -> dict:
    return load_sample(store, "sales_2026.csv")


@pytest.fixture
def students(store) -> dict:
    return load_sample(store, "students_marks.csv")


@pytest.fixture
def hr(store) -> dict:
    return load_sample(store, "company_hr.xlsx")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c

"""Deploy settings: the Render host is allowed in CORS."""
from app.config import Settings


def test_render_host_is_allowed_for_cors(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "insightbot.onrender.com")
    origins = Settings(cors_origins="http://localhost:5173").cors_origin_list
    assert origins == ["http://localhost:5173", "https://insightbot.onrender.com"]
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME")
    assert Settings(cors_origins="http://localhost:5173").cors_origin_list == ["http://localhost:5173"]

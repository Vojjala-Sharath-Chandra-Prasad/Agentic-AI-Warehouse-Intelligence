from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.agents import llm
from app.config import settings
from app.main import app


def test_gemini_llm_none_without_key(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "")
    assert llm.get_gemini_llm() is None
    assert llm.generate_agent_insight("Summarize metrics", fallback="fallback") == "fallback"


def test_gemini_llm_uses_gemini_or_google_api_key(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIza-test-gemini-key")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    model = llm.get_gemini_llm()
    assert model is not None
    assert model.model == "gemini-3.5-flash-lite"

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "AIza-test-google-key")
    fallback_model = llm.get_gemini_llm()
    assert fallback_model is not None
    assert fallback_model.model == "gemini-3.5-flash-lite"


def test_generate_agent_insight_extracts_text_and_handles_errors(monkeypatch):
    monkeypatch.setattr(
        llm,
        "get_gemini_llm",
        lambda temperature=0.2: SimpleNamespace(
            invoke=lambda prompt: SimpleNamespace(
                content=[{"type": "text", "text": "Coimbatore offers lowest TCO."}]
            )
        ),
    )
    assert (
        llm.generate_agent_insight("Compare sites", fallback="default")
        == "Coimbatore offers lowest TCO."
    )

    def failing_invoke(_prompt):
        raise RuntimeError("Upstream quota exceeded")

    monkeypatch.setattr(
        llm,
        "get_gemini_llm",
        lambda temperature=0.2: SimpleNamespace(invoke=failing_invoke),
    )
    assert (
        llm.generate_agent_insight("Compare sites", fallback="safe fallback")
        == "safe fallback"
    )


def test_health_reports_gemini_provider(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "")
    with TestClient(app) as client:
        data = client.get("/api/v1/health").json()
        assert data["ai_provider"] == "gemini"
        assert data["ai_configured"] is False

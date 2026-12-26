"""Shared Google Gemini client for Warehouse Intelligence LangGraph agents."""

from google.genai.errors import APIError
from httpx2 import HTTPError as HttpxError
from langchain_core.exceptions import LangChainException
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import settings


def get_gemini_llm(temperature: float | None = None) -> ChatGoogleGenerativeAI | None:
    """Return a configured Gemini chat model, or None when no API key is set."""
    api_key = settings.gemini_key
    if not api_key:
        return None
    kwargs = {
        "model": settings.GEMINI_MODEL,
        "google_api_key": api_key,
        # Gemini requires a deadline of at least ten seconds for this model.
        "timeout": 12.0,
        "max_retries": 0,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    return ChatGoogleGenerativeAI(**kwargs)


def _extract_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(p.strip() for p in parts if p.strip()).strip()
    return ""


def valid_explanation(data, summary_key: str, list_keys: tuple[str, ...]) -> bool:
    """Reject malformed provider output before merging with computed metrics."""
    if not isinstance(data, dict) or not isinstance(data.get(summary_key), str):
        return False
    if not data[summary_key].strip():
        return False
    for key in list_keys:
        values = data.get(key, [])
        if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
            return False
    return True


def generate_agent_insight(
    prompt: str,
    *,
    temperature: float | None = None,
    fallback: str | None = None,
) -> str | None:
    """Invoke Gemini on non-sensitive aggregated metrics, returning fallback on failure."""
    try:
        llm = get_gemini_llm(temperature=temperature)
        if llm is None:
            return fallback
        response = llm.invoke(prompt)
        text = _extract_text(getattr(response, "content", None))
        return text or fallback
    except (APIError, HttpxError, LangChainException, ValueError, RuntimeError, OSError):
        return fallback

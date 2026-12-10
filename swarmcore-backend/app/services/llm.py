import logging
from typing import Any
import httpx

from app.config import get_settings

logger = logging.getLogger("swarmcore.llm")


class LLMService:
    """Provider-agnostic LLM wrapper supporting rules (default), gemini, and anthropic with silent rules fallback."""

    def get_status(self) -> dict[str, Any]:
        settings = get_settings()
        provider = (settings.LLM_PROVIDER or "rules").strip().lower()
        has_key = bool((settings.LLM_API_KEY or "").strip())
        has_model = bool((settings.LLM_MODEL or "").strip())
        ai_active = provider in ("gemini", "anthropic") and has_key and has_model
        return {
            "mode": "ai" if ai_active else "rules",
            "provider": provider if ai_active else "rules",
            "model": settings.LLM_MODEL if ai_active else "deterministic-rules-v1",
        }

    def generate_text(self, prompt: str, fallback_text: str) -> tuple[str, str]:
        """Return (text, mode_used) where mode_used is 'ai' or 'rules'."""
        settings = get_settings()
        provider = (settings.LLM_PROVIDER or "rules").strip().lower()
        api_key = (settings.LLM_API_KEY or "").strip()
        model = (settings.LLM_MODEL or "").strip()

        if provider == "rules" or not api_key or not model:
            return fallback_text, "rules"

        try:
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                resp = httpx.post(
                    url,
                    params={"key": api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=8.0,
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return (text or fallback_text), "ai"

            if provider == "anthropic":
                resp = httpx.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 500,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    timeout=8.0,
                )
                resp.raise_for_status()
                data = resp.json()
                text = "".join(block.get("text", "") for block in data.get("content", [])).strip()
                return (text or fallback_text), "ai"
        except Exception as exc:
            logger.warning("LLM provider '%s' failed (%s); falling back to rules mode.", provider, exc)

        return fallback_text, "rules"


llm_service = LLMService()

"""HTTP fetchers for LiteLLM, OpenRouter, and models.dev lifecycle sources (stdlib only)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from typing import Any

LITELLM_PRICES_URL = (
    "https://raw.githubusercontent.com/BerriAI/litellm/main/"
    "model_prices_and_context_window.json"
)
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
MODELS_DEV_URL = "https://models.dev/api.json"
DEFAULT_USER_AGENT = "ai-deprecation-radar/1.0"


def fetch_json(url: str, timeout: int = 30) -> Any:
    """Fetch and decode a JSON payload from ``url``."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw)


def fetch_litellm_catalog(timeout: int = 30) -> tuple[dict[str, dict[str, Any]], bool]:
    """Fetch LiteLLM model cost & deprecation map, returning ``(data, ok)``."""
    try:
        payload = fetch_json(LITELLM_PRICES_URL, timeout=timeout)
        if isinstance(payload, dict):
            return payload, True
        print("Warning: Unexpected LiteLLM response shape; expected JSON object.", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        print(f"Warning: LiteLLM fetch failed ({exc}); continuing with remaining sources.", file=sys.stderr)
    return {}, False


def fetch_openrouter_models(timeout: int = 30) -> tuple[list[dict[str, Any]], bool]:
    """Fetch OpenRouter models list, returning ``(models, ok)``."""
    try:
        payload = fetch_json(OPENROUTER_MODELS_URL, timeout=timeout)
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, list):
            return data, True
        print("Warning: Unexpected OpenRouter response shape; missing 'data' list.", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        print(f"Warning: OpenRouter fetch failed ({exc}); continuing with remaining sources.", file=sys.stderr)
    return [], False


def fetch_models_dev(timeout: int = 30) -> tuple[dict[str, Any], bool]:
    """Fetch models.dev catalog for metadata enrichment, returning ``(data, ok)``."""
    try:
        payload = fetch_json(MODELS_DEV_URL, timeout=timeout)
        if isinstance(payload, dict):
            return payload, True
        print("Warning: Unexpected models.dev response shape; expected JSON object.", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        print(f"Warning: models.dev fetch failed ({exc}); continuing without it.", file=sys.stderr)
    return {}, False

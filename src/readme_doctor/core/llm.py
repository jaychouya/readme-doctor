from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

_RETRYABLE_HTTP = {429, 502, 503, 504}


class LLMClient(Protocol):
    model: str

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]: ...


class OpenAICompatClient:
    """Minimal zero-dependency client for any OpenAI-compatible chat completions API."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_sec: int = 90,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.model = model or os.environ.get("README_DOCTOR_MODEL") or "gpt-4o-mini"
        self.timeout_sec = timeout_sec

        if not self.api_key:
            raise ValueError(
                "Missing API key. Set OPENAI_API_KEY (and optionally OPENAI_BASE_URL / README_DOCTOR_MODEL)."
            )

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
        }
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "readme-doctor/0.1.0",
            },
            method="POST",
        )
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
                last_err = RuntimeError(f"LLM API error (HTTP {exc.code}): {err_body}")
                if exc.code in _RETRYABLE_HTTP and attempt < 2:
                    time.sleep(2**attempt)
                    continue
                raise last_err from exc
            except urllib.error.URLError as exc:
                last_err = RuntimeError(f"LLM network error: {exc.reason}")
                if attempt < 2:
                    time.sleep(2**attempt)
                    continue
                raise last_err from exc
        else:
            raise last_err or RuntimeError("LLM request failed after retries.")

        choices = data.get("choices") or []
        if not choices or "message" not in choices[0]:
            raise RuntimeError(f"Unexpected LLM response shape: {str(data)[:400]}")
        return choices[0]["message"]

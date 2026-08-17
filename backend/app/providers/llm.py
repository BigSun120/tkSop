from __future__ import annotations

from typing import Any

import httpx


class LLMError(RuntimeError):
    """A safe, user-facing language-model integration error."""


class OpenAICompatibleClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip():
            raise LLMError("LLM API key is not configured")
        if not model.strip():
            raise LLMError("LLM model is not configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def complete(self, messages: list[dict[str, str]], *, model: str | None = None) -> str:
        try:
            response = self._client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": model or self.model, "messages": messages, "temperature": 0.7},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"LLM HTTP request failed ({exc.response.status_code})") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError("LLM request could not be completed") from exc
        if not isinstance(payload, dict):
            raise LLMError("LLM returned an invalid response")
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise LLMError("LLM returned no completion")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM returned an empty completion")
        return content.strip()

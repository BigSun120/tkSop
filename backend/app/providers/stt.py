from __future__ import annotations

from typing import Any, BinaryIO

import httpx


class SpeechRecognitionError(RuntimeError):
    pass


class TranscriptionClient:
    def __init__(self, api_key: str, *, base_url: str, model: str, timeout: float = 180.0, client: httpx.Client | None = None) -> None:
        if not api_key.strip():
            raise SpeechRecognitionError("speech recognition API key is not configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def transcribe(self, audio: BinaryIO, filename: str, *, model: str | None = None) -> dict[str, Any]:
        try:
            response = self._client.post(
                f"{self.base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                data={"model": model or self.model, "response_format": "verbose_json"},
                files={"file": (filename, audio, "audio/mpeg")},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise SpeechRecognitionError(f"speech recognition HTTP request failed ({exc.response.status_code})") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise SpeechRecognitionError("speech recognition request could not be completed") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise SpeechRecognitionError("speech recognition returned no text")
        return payload

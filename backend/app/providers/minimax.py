from __future__ import annotations

from typing import Any, BinaryIO

import httpx


class MiniMaxError(RuntimeError):
    """A safe, user-facing MiniMax integration error."""


def _message(payload: Any) -> str:
    if not isinstance(payload, dict):
        return "MiniMax returned an invalid response"
    base = payload.get("base_resp")
    if isinstance(base, dict):
        detail = base.get("status_msg") or base.get("status_message")
        if isinstance(detail, str) and detail.strip():
            return detail.strip()[:300]
    detail = payload.get("message") or payload.get("error")
    return detail.strip()[:300] if isinstance(detail, str) and detail.strip() else "MiniMax request failed"


class MiniMaxClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.minimaxi.com",
        model: str = "speech-2.8-hd",
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip():
            raise MiniMaxError("MiniMax API key is not configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    def _post(self, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._client.post(f"{self.base_url}{path}", headers=self._headers, **kwargs)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise MiniMaxError(f"MiniMax HTTP request failed ({exc.response.status_code})") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise MiniMaxError("MiniMax request could not be completed") from exc
        if not isinstance(payload, dict):
            raise MiniMaxError("MiniMax returned an invalid response")
        base = payload.get("base_resp")
        if isinstance(base, dict) and base.get("status_code") not in (None, 0, "0"):
            raise MiniMaxError(_message(payload))
        return payload

    def upload_clone_audio(self, file: BinaryIO, filename: str, content_type: str) -> str:
        payload = self._post(
            "/v1/files/upload",
            data={"purpose": "voice_clone"},
            files={"file": (filename, file, content_type)},
        )
        file_data = payload.get("file")
        file_id = file_data.get("file_id") if isinstance(file_data, dict) else payload.get("file_id")
        if not isinstance(file_id, str) or not file_id:
            raise MiniMaxError("MiniMax did not return a clone file id")
        return file_id

    def clone_voice(
        self,
        *,
        file_id: str,
        voice_id: str,
        model: str | None = None,
        prompt_text: str | None = None,
    ) -> str:
        body: dict[str, Any] = {"file_id": file_id, "voice_id": voice_id, "model": model or self.model}
        if prompt_text:
            body["text"] = prompt_text
        payload = self._post("/v1/voice_clone", json=body)
        returned = payload.get("voice_id") or payload.get("clone_voice_id")
        if not isinstance(returned, str) or not returned:
            raise MiniMaxError("MiniMax did not return a voice id")
        return returned

    def synthesize(
        self,
        *,
        text: str,
        voice_id: str,
        model: str | None = None,
        speed: float = 1.0,
        pitch: int = 0,
        volume: float = 1.0,
    ) -> bytes:
        payload = self._post(
            "/v1/t2a_v2",
            json={
                "model": model or self.model,
                "text": text,
                "stream": False,
                "voice_setting": {"voice_id": voice_id, "speed": speed, "pitch": pitch, "vol": volume},
                "audio_setting": {"sample_rate": 32000, "bitrate": 128000, "format": "mp3", "channel": 1},
                "subtitle_enable": False,
            },
        )
        data = payload.get("data")
        encoded = data.get("audio") if isinstance(data, dict) else payload.get("audio")
        if not isinstance(encoded, str) or not encoded:
            raise MiniMaxError("MiniMax did not return audio data")
        try:
            return bytes.fromhex(encoded)
        except ValueError as exc:
            raise MiniMaxError("MiniMax returned invalid audio data") from exc

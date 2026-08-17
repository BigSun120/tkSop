from __future__ import annotations

import base64
from typing import BinaryIO

import httpx


class ImageGenerationError(RuntimeError):
    pass


class ImageEditClient:
    def __init__(self, api_key: str, *, base_url: str, model: str, timeout: float = 180.0, client: httpx.Client | None = None) -> None:
        if not api_key.strip():
            raise ImageGenerationError("image API key is not configured")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def edit(self, image: BinaryIO, filename: str, prompt: str, *, model: str | None = None) -> bytes:
        try:
            response = self._client.post(
                f"{self.base_url}/images/edits",
                headers={"Authorization": f"Bearer {self.api_key}"},
                data={"model": model or self.model, "prompt": prompt},
                files={"image": (filename, image, "image/png")},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            raise ImageGenerationError(f"image API HTTP request failed ({exc.response.status_code})") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ImageGenerationError("image API request could not be completed") from exc
        try:
            encoded = payload["data"][0]["b64_json"]
            return base64.b64decode(encoded, validate=True)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ImageGenerationError("image API returned no valid image") from exc

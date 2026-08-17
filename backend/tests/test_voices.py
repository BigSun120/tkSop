from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pytest

from app.models import Project
from app.providers.minimax import MiniMaxClient, MiniMaxError
from app.services.storage import ProjectStorage
from app.services.voices import VoiceService, VoiceServiceError, validate_voice_id


class FakeMiniMax:
    def __init__(self) -> None:
        self.uploads = 0

    def upload_clone_audio(self, file: object, filename: str, content_type: str) -> str:
        self.uploads += 1
        return "file-1"

    def clone_voice(self, **_: object) -> str:
        return "voice_local_1"

    def synthesize(self, **_: object) -> bytes:
        return b"fake-mp3"


def test_voice_clone_keeps_original_and_reuses_profile(tmp_path: Path) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")
    client = FakeMiniMax()
    service = VoiceService(storage)

    profile = service.clone(
        name="我的固定音色",
        voice_id="voice123",
        filename="sample.wav",
        stream=io.BytesIO(b"original-audio"),
        client=client,  # type: ignore[arg-type]
    )
    assert (tmp_path / "voices" / "voice123" / "original.wav").read_bytes() == b"original-audio"
    stored = storage.get(type(profile), profile.id)
    assert stored is not None
    assert stored.settings["original_path"] == "voices/voice123/original.wav"
    assert "file-1" not in json.dumps({"id": profile.id, "voice_id": profile.voice_id})

    project = storage.create(Project(name="语音项目"))
    _, output_path, size = service.synthesize(
        profile.id,
        text="这是一次固定音色合成。",
        project_id=project.id,
        client=client,  # type: ignore[arg-type]
    )
    assert output_path.startswith(f"projects/{project.id}/audio/")
    assert size == len(b"fake-mp3")
    assert client.uploads == 1
    storage.close()


@pytest.mark.parametrize("value", ["short", "1voice123", "voice123-", "voice123_"])
def test_voice_id_rules(value: str) -> None:
    with pytest.raises(VoiceServiceError):
        validate_voice_id(value)


def test_minimax_decodes_audio_and_hides_http_details() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/t2a_v2":
            return httpx.Response(200, json={"base_resp": {"status_code": 0}, "data": {"audio": "00ff"}})
        return httpx.Response(200, json={"base_resp": {"status_code": 1004, "status_msg": "bad api key"}})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = MiniMaxClient("secret-key", base_url="https://example.test", client=http_client)
    assert client.synthesize(text="hello", voice_id="voice123") == b"\x00\xff"
    with pytest.raises(MiniMaxError, match="bad api key"):
        client._post("/v1/files/upload")
    client.close()


def test_minimax_rejects_invalid_hex() -> None:
    http_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"base_resp": {"status_code": 0}, "data": {"audio": "not-hex"}})
        )
    )
    client = MiniMaxClient("secret-key", base_url="https://example.test", client=http_client)
    with pytest.raises(MiniMaxError, match="invalid audio"):
        client.synthesize(text="hello", voice_id="voice123")
    client.close()

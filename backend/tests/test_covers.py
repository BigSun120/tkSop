from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace

import httpx

from app.models import MediaAsset, Project
from app.providers.image import ImageEditClient
from app.services.covers import CoverService
from app.services.storage import ProjectStorage


def test_cover_generation_extracts_reference_and_saves_version(tmp_path: Path, monkeypatch) -> None:
    storage = ProjectStorage(workspace_root=tmp_path, database_path=tmp_path / "db.sqlite3")
    project = storage.create(Project(name="封面项目"))
    project_dir = storage.project_dir(project.id)
    source = project_dir / "source" / "clip.mp4"
    source.write_bytes(b"video")
    asset = storage.create(
        MediaAsset(
            project_id=project.id,
            filename="clip.mp4",
            storage_path="source/clip.mp4",
            media_type="video/mp4",
            metadata={"kind": "video"},
        )
    )

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"first-frame")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("app.services.covers.subprocess.run", fake_run)

    class FakeImage:
        def edit(self, image, filename: str, prompt: str, *, model: str | None = None) -> bytes:
            assert image.read() == b"first-frame"
            return b"cover-png"

    version, reference = CoverService(storage).generate(
        project.id, asset.id, "力量感女性成长封面", FakeImage()  # type: ignore[arg-type]
    )
    assert reference == "cover/reference.png"
    assert version.image_path == "cover/cover.png"
    assert (project_dir / version.image_path).read_bytes() == b"cover-png"
    storage.close()


def test_image_client_decodes_base64_image() -> None:
    encoded = base64.b64encode(b"png").decode()
    http_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": [{"b64_json": encoded}]})
        )
    )
    client = ImageEditClient("secret", base_url="https://example.test/v1", model="image", client=http_client)
    assert client.edit(__import__("io").BytesIO(b"frame"), "frame.png", "封面") == b"png"
    client.close()

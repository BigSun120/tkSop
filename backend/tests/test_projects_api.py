import io
import json
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.projects import get_project_storage
from app.main import app
from app.services import projects as projects_service
from app.services.projects import MediaProbeError, ProjectService
from app.services.storage import ProjectStorage


@pytest.fixture
def project_client(tmp_path: Path) -> Iterator[tuple[TestClient, ProjectStorage]]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    app.dependency_overrides[get_project_storage] = lambda: storage
    try:
        yield TestClient(app), storage
    finally:
        app.dependency_overrides.clear()
        storage.close()


def create_project(client: TestClient, name: str = "Demo") -> dict:
    response = client.post(
        "/api/projects",
        json={"name": name, "description": "A test project"},
    )
    assert response.status_code == 201
    return response.json()


def test_project_create_list_and_detail(project_client: tuple[TestClient, ProjectStorage]) -> None:
    client, _ = project_client

    created = create_project(client)

    listed = client.get("/api/projects")
    assert listed.status_code == 200
    assert listed.json() == [created]
    assert created["name"] == "Demo"
    assert created["description"] == "A test project"
    assert created["created_at"]
    assert created["updated_at"]

    detail = client.get(f"/api/projects/{created['id']}")
    assert detail.status_code == 200
    assert detail.json() == {**created, "assets": []}


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_project_create_rejects_empty_or_whitespace_name(
    project_client: tuple[TestClient, ProjectStorage], name: str
) -> None:
    client, storage = project_client

    response = client.post("/api/projects", json={"name": name})

    assert response.status_code == 422
    assert "Project name cannot be empty" in response.json()["detail"][0]["msg"]
    assert (
        storage.connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0
    )


def test_project_service_rejects_empty_or_whitespace_name(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    _, storage = project_client

    with pytest.raises(ValueError, match="Project name cannot be empty"):
        ProjectService(storage).create_project(" \t\n")


def test_project_detail_returns_404_for_unknown_project(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, _ = project_client

    response = client.get("/api/projects/missing")

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found: missing"


def test_project_patch_and_put_update_only_provided_fields(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, _ = project_client
    project = create_project(client)

    patched = client.patch(
        f"/api/projects/{project['id']}",
        json={"name": "Renamed"},
    )
    replaced = client.put(
        f"/api/projects/{project['id']}",
        json={"description": "Updated description"},
    )

    assert patched.status_code == replaced.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["description"] == "A test project"
    assert replaced.json()["name"] == "Renamed"
    assert replaced.json()["description"] == "Updated description"

    invalid = client.patch(f"/api/projects/{project['id']}", json={"name": "   "})
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "Project name cannot be empty"


def test_project_delete_removes_only_owned_project_data(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)
    sibling = storage.workspace_root / "keep-me.txt"
    sibling.write_text("keep", encoding="utf-8")
    uploaded = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("script.txt", b"script", "text/plain")},
    )
    assert uploaded.status_code == 201
    project_dir = storage.workspace_root / "projects" / project["id"]
    assert project_dir.is_dir()

    response = client.delete(f"/api/projects/{project['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
    assert not project_dir.exists()
    assert sibling.read_text(encoding="utf-8") == "keep"
    assert storage.connection.execute(
        "SELECT 1 FROM media_assets WHERE project_id = ?", (project["id"],)
    ).fetchone() is None


def test_project_delete_returns_404_for_unknown_project(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, _ = project_client

    response = client.delete("/api/projects/missing")

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found: missing"


def test_unknown_asset_extension_returns_clear_4xx(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, _ = project_client
    project = create_project(client)

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("notes.exe", b"not supported", "application/octet-stream")},
    )

    assert response.status_code == 415
    assert "Unsupported asset extension" in response.json()["detail"]


def test_text_and_image_uploads_store_metadata_and_source_files(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)

    text_response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("script.md", b"# Hello", "text/markdown")},
    )
    image_response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("cover.png", b"png-bytes", "image/png")},
    )

    assert text_response.status_code == 201
    assert image_response.status_code == 201
    text_asset = text_response.json()
    image_asset = image_response.json()
    assert text_asset["metadata"] == {"kind": "text"}
    assert image_asset["metadata"] == {"kind": "image"}
    assert text_asset["storage_path"].startswith("source/")
    assert image_asset["storage_path"].startswith("source/")
    assert (storage.workspace_root / "projects" / project["id"] / text_asset["storage_path"]).read_bytes() == b"# Hello"
    assert (storage.workspace_root / "projects" / project["id"] / image_asset["storage_path"]).read_bytes() == b"png-bytes"


def test_media_upload_uses_ffprobe_metadata_boundary_mock(
    project_client: tuple[TestClient, ProjectStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = project_client
    project = create_project(client)
    ffprobe_json = {
        "streams": [
            {
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "r_frame_rate": "30000/1001",
            },
            {"codec_name": "aac", "sample_rate": "48000"},
        ],
        "format": {"duration": "12.5"},
    }

    monkeypatch.setattr(projects_service.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(
        projects_service.subprocess,
        "run",
        lambda *args, **kwargs: projects_service.subprocess.CompletedProcess(
            args[0], 0, stdout=json.dumps(ffprobe_json), stderr=""
        ),
    )

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("clip.mp4", b"mock-media", "video/mp4")},
    )

    assert response.status_code == 201
    assert response.json()["metadata"] == {
        "kind": "video",
        "duration": 12.5,
        "width": 1920,
        "height": 1080,
        "frame_rate": 29.97002997002997,
        "codec": "h264",
        "sample_rate": 48000,
    }


def test_media_upload_returns_readable_error_when_ffprobe_is_missing(
    project_client: tuple[TestClient, ProjectStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = project_client
    project = create_project(client)
    monkeypatch.setattr(projects_service.shutil, "which", lambda _: None)

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("clip.mp4", b"mock-media", "video/mp4")},
    )

    assert response.status_code == 422
    assert "FFprobe is not installed" in response.json()["detail"]


def test_media_probe_timeout_is_a_readable_import_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: dict[str, object] = {}

    def timeout(*args: object, **kwargs: object) -> None:
        calls.update(kwargs)
        raise subprocess.TimeoutExpired("ffprobe", 1)

    monkeypatch.setattr(projects_service.shutil, "which", lambda _: "ffprobe")
    monkeypatch.setattr(projects_service.subprocess, "run", timeout)

    with pytest.raises(MediaProbeError, match="FFprobe timed out"):
        projects_service.probe_media(tmp_path / "clip.mp4")

    assert calls["timeout"] == projects_service.settings.ffprobe_timeout_seconds


def test_upload_is_streamed_and_enforces_single_file_limit(
    project_client: tuple[TestClient, ProjectStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, storage = project_client
    project = create_project(client)
    monkeypatch.setattr(projects_service.settings, "max_import_bytes", 5)

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("too-large.txt", b"123456", "text/plain")},
    )

    assert response.status_code == 413
    assert "maximum allowed size of 5 bytes" in response.json()["detail"]
    assert list((storage.workspace_root / "projects" / project["id"] / "source").iterdir()) == []


def test_upload_reader_is_consumed_in_chunks(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)

    class TrackingStream(io.BytesIO):
        read_sizes: list[int] = []

        def read(self, size: int = -1) -> bytes:
            self.read_sizes.append(size)
            return super().read(size)

    stream = TrackingStream(b"x" * (1024 * 1024 + 1))
    asset = ProjectService(storage).import_upload(
        project["id"], "large.txt", stream, "text/plain"
    )

    assert asset.size_bytes == 1024 * 1024 + 1
    assert len(stream.read_sizes) >= 3
    assert max(stream.read_sizes) <= 1024 * 1024


def test_repeated_source_filename_is_not_overwritten(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)

    first = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("clip.txt", b"first", "text/plain")},
    )
    second = client.post(
        f"/api/projects/{project['id']}/assets",
        files={"file": ("clip.txt", b"second", "text/plain")},
    )

    assert first.status_code == second.status_code == 201
    assert first.json()["storage_path"] == "source/clip.txt"
    assert second.json()["storage_path"] == "source/clip-1.txt"
    project_dir = storage.workspace_root / "projects" / project["id"]
    assert (project_dir / "source/clip.txt").read_bytes() == b"first"
    assert (project_dir / "source/clip-1.txt").read_bytes() == b"second"


def test_local_path_mode_rejects_path_outside_workspace(
    project_client: tuple[TestClient, ProjectStorage],
    tmp_path: Path,
) -> None:
    client, storage = project_client
    project = create_project(client)
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("outside", encoding="utf-8")

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"local_path": str(outside_file)},
    )

    assert response.status_code == 400
    assert "workspace" in response.json()["detail"]
    assert not (storage.workspace_root / "projects" / project["id"] / "source/outside.txt").exists()


def test_local_path_mode_copies_a_workspace_file(
    project_client: tuple[TestClient, ProjectStorage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, storage = project_client
    project = create_project(client)
    source_file = storage.workspace_root / "incoming" / "voice.wav"
    source_file.parent.mkdir()
    source_file.write_bytes(b"wav-bytes")
    monkeypatch.setattr(projects_service.shutil, "which", lambda _: None)

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"local_path": str(source_file)},
    )

    assert response.status_code == 422
    assert "FFprobe is not installed" in response.json()["detail"]
    assert source_file.read_bytes() == b"wav-bytes"


def test_local_path_copy_is_default_and_distinguishes_source_and_storage(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)
    source_file = storage.workspace_root / "incoming" / "script.txt"
    source_file.parent.mkdir()
    source_file.write_text("copied", encoding="utf-8")

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"local_path": "incoming/script.txt"},
    )

    assert response.status_code == 201
    asset = response.json()
    assert asset["import_mode"] == "copy"
    assert asset["source_path"] == str(source_file.resolve())
    assert asset["storage_path"] == "source/script.txt"
    assert (storage.workspace_root / "projects" / project["id"] / "source/script.txt").read_text(
        encoding="utf-8"
    ) == "copied"
    row = storage.connection.execute(
        "SELECT source_path, storage_path, import_mode FROM media_assets WHERE id = ?",
        (asset["id"],),
    ).fetchone()
    assert tuple(row) == (str(source_file.resolve()), "source/script.txt", "copy")


def test_local_path_reference_does_not_copy_and_is_persisted_as_reference(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)
    source_file = storage.workspace_root / "incoming" / "reference.txt"
    source_file.parent.mkdir()
    source_file.write_text("referenced", encoding="utf-8")

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"local_path": str(source_file), "import_mode": "reference"},
    )

    assert response.status_code == 201
    asset = response.json()
    resolved_source = str(source_file.resolve())
    assert asset["import_mode"] == "reference"
    assert asset["source_path"] == resolved_source
    assert asset["storage_path"] == resolved_source
    assert not (storage.workspace_root / "projects" / project["id"] / "source/reference.txt").exists()
    row = storage.connection.execute(
        "SELECT source_path, storage_path, import_mode FROM media_assets WHERE id = ?",
        (asset["id"],),
    ).fetchone()
    assert tuple(row) == (resolved_source, resolved_source, "reference")


def test_local_path_rejects_unknown_import_mode(
    project_client: tuple[TestClient, ProjectStorage],
) -> None:
    client, storage = project_client
    project = create_project(client)
    source_file = storage.workspace_root / "incoming" / "script.txt"
    source_file.parent.mkdir()
    source_file.write_text("content", encoding="utf-8")

    response = client.post(
        f"/api/projects/{project['id']}/assets",
        data={"local_path": str(source_file), "import_mode": "link"},
    )

    assert response.status_code == 422
    assert "use copy or reference" in response.json()["detail"]

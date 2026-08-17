import sqlite3
import subprocess
from collections.abc import Iterator
from dataclasses import is_dataclass
from pathlib import Path
from uuid import UUID

import pytest

from app.models import (
    Conversation,
    CoverVersion,
    MediaAsset,
    Project,
    Provider,
    RenderTask,
    ScriptVersion,
    VoiceProfile,
)
from app.db import init_db
from app.services.storage import PathTraversalError, ProjectStorage


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[ProjectStorage]:
    workspace_root = tmp_path / "workspace"
    storage = ProjectStorage(
        workspace_root=workspace_root,
        database_path=workspace_root / "state.sqlite3",
    )
    try:
        yield storage
    finally:
        storage.close()


def test_database_initializes_and_persists_all_entities(storage: ProjectStorage) -> None:
    expected_tables = {
        "projects",
        "media_assets",
        "providers",
        "voice_profiles",
        "conversations",
        "script_versions",
        "cover_versions",
        "render_tasks",
    }
    with sqlite3.connect(storage.database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert expected_tables <= tables

    project = storage.create(Project(name="Demo"))
    provider = storage.create(
        Provider(name="Local", provider_type="local", config={"region": "test"})
    )
    entities = [
        project,
        MediaAsset(
            project_id=project.id,
            filename="source.mp4",
            storage_path="source/source.mp4",
            media_type="video/mp4",
        ),
        provider,
        VoiceProfile(
            project_id=project.id,
            provider_id=provider.id,
            name="Narrator",
            voice_id="voice-1",
            settings={"speed": 1.0},
        ),
        Conversation(
            project_id=project.id,
            title="Draft",
            messages=[{"role": "user", "content": "Hello"}],
        ),
        ScriptVersion(project_id=project.id, version=1, content="Hello world"),
        CoverVersion(
            project_id=project.id,
            version=1,
            image_path="cover/cover.png",
        ),
        RenderTask(
            project_id=project.id,
            task_type="render",
            input_json={"media_ids": ["asset-1"]},
        ),
    ]
    for entity in entities[1:]:
        if entity is provider:
            continue
        storage.create(entity)

    for entity in entities:
        restored = storage.get(type(entity), entity.id)
        assert restored is not None
        assert restored.id == entity.id
        UUID(restored.id)
        assert restored.created_at == entity.created_at

    assert storage.get(Project, "missing") is None
    assert storage.get(RenderTask, entities[-1].id).input_json == {
        "media_ids": ["asset-1"]
    }


def test_init_db_creates_required_tables_and_columns() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        init_db(connection)

        expected_tables = {
            "projects",
            "media_assets",
            "providers",
            "voice_profiles",
            "conversations",
            "script_versions",
            "cover_versions",
            "render_tasks",
        }
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert expected_tables <= tables

        for table in expected_tables:
            columns = {
                row[1]
                for row in connection.execute(f"PRAGMA table_info({table})")
            }
            assert {"id", "created_at", "updated_at"} <= columns

        render_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(render_tasks)")
        }
        assert {
            "status",
            "progress",
            "current_step",
            "error_message",
            "input_json",
            "output_json",
        } <= render_columns
    finally:
        connection.close()


def test_domain_entities_are_dataclasses() -> None:
    assert all(
        is_dataclass(model)
        for model in (
            Project,
            MediaAsset,
            Provider,
            VoiceProfile,
            Conversation,
            ScriptVersion,
            CoverVersion,
            RenderTask,
        )
    )


def test_project_directory_is_created_with_required_subdirectories(
    storage: ProjectStorage,
) -> None:
    project_dir = storage.project_dir("project-1")

    assert project_dir.is_dir()
    assert {
        "source",
        "audio",
        "cover",
        "subtitle",
        "output",
        "logs",
    } == {path.name for path in project_dir.iterdir()}
    assert project_dir.is_relative_to(storage.workspace_root)


def test_source_file_path_never_overwrites_an_existing_source(
    storage: ProjectStorage,
) -> None:
    first = storage.save_source_file("project-1", "clip.mp4", b"original")

    second = storage.save_source_file("project-1", "clip.mp4", b"replacement")

    assert second != first
    assert second.name == "clip-1.mp4"
    assert first.read_bytes() == b"original"
    assert second.read_bytes() == b"replacement"


def test_project_and_filename_path_traversal_are_rejected(
    storage: ProjectStorage,
) -> None:
    with pytest.raises(PathTraversalError):
        storage.project_dir("../outside")
    with pytest.raises(PathTraversalError):
        storage.source_file_path("project-1", "../outside.mp4")
    with pytest.raises(PathTraversalError):
        storage.source_file_path("project-1", "nested/outside.mp4")


def test_workspace_symlink_to_sibling_project_is_rejected(
    storage: ProjectStorage,
) -> None:
    project_b = storage.project_dir("project-b")
    project_a = project_b.parent / "project-a"
    try:
        project_a.symlink_to(project_b, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlink unavailable: {exc}")

    with pytest.raises(PathTraversalError, match="symlink or junction"):
        storage.save_source_file("project-a", "should-not-write.txt", b"nope")

    assert not (project_b / "source" / "should-not-write.txt").exists()


def test_workspace_symlink_to_outside_is_rejected(
    storage: ProjectStorage,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = storage.workspace_root / "incoming-link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlink unavailable: {exc}")

    with pytest.raises(PathTraversalError, match="symlink or junction"):
        storage.resolve_workspace_path(link / "file.txt")


def test_delete_project_keeps_directory_when_database_transaction_fails(
    storage: ProjectStorage,
) -> None:
    project = storage.create_project(Project(name="Keep files on failure"))
    project_dir = storage.workspace_root / "projects" / project.id
    marker = project_dir / "source" / "marker.txt"
    marker.write_text("keep", encoding="utf-8")
    storage.connection.execute(
        """
        CREATE TRIGGER fail_project_delete
        BEFORE DELETE ON projects
        BEGIN
            SELECT RAISE(ABORT, 'forced delete failure');
        END
        """
    )
    storage.connection.commit()

    with pytest.raises(sqlite3.IntegrityError, match="forced delete failure"):
        storage.delete_project(project.id)

    assert project_dir.is_dir()
    assert marker.read_text(encoding="utf-8") == "keep"
    assert storage.get_project(project.id) is not None


def test_delete_project_keeps_committed_orphan_directory_when_cleanup_fails(
    storage: ProjectStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = storage.create_project(Project(name="Recoverable cleanup"))
    project_dir = storage.workspace_root / "projects" / project.id
    marker = project_dir / "source" / "marker.txt"
    marker.write_text("keep", encoding="utf-8")

    def fail_cleanup(path: Path) -> None:
        assert path == project_dir
        raise OSError("forced cleanup failure")

    monkeypatch.setattr("app.services.storage.shutil.rmtree", fail_cleanup)

    with pytest.raises(OSError, match="forced cleanup failure"):
        storage.delete_project(project.id)

    assert storage.get_project(project.id) is None
    assert marker.read_text(encoding="utf-8") == "keep"


def test_database_paths_outside_workspace_are_rejected(tmp_path: Path) -> None:
    workspace_root = tmp_path / "workspace"

    with pytest.raises(PathTraversalError):
        ProjectStorage(
            workspace_root=workspace_root,
            database_path=tmp_path / "outside.sqlite3",
        )
    with pytest.raises(PathTraversalError):
        ProjectStorage(
            workspace_root=workspace_root,
            database_path=Path("../outside.sqlite3"),
        )


def test_external_connection_does_not_bypass_database_path_boundary(
    tmp_path: Path,
) -> None:
    connection = sqlite3.connect(":memory:")
    try:
        with pytest.raises(PathTraversalError):
            ProjectStorage(
                workspace_root=tmp_path / "workspace",
                database_path=tmp_path / "outside.sqlite3",
                connection=connection,
            )
    finally:
        connection.close()


def test_external_in_memory_connection_is_allowed_without_database_path(
    tmp_path: Path,
) -> None:
    connection = sqlite3.connect(":memory:")
    try:
        storage = ProjectStorage(
            workspace_root=tmp_path / "workspace",
            connection=connection,
        )
        try:
            assert storage.database_path == Path(":memory:")
        finally:
            storage.close()
    finally:
        connection.close()


def test_external_file_connection_outside_workspace_is_rejected(
    tmp_path: Path,
) -> None:
    connection = sqlite3.connect(str(tmp_path / "outside.sqlite3"))
    try:
        with pytest.raises(PathTraversalError):
            ProjectStorage(
                workspace_root=tmp_path / "workspace",
                connection=connection,
            )
    finally:
        connection.close()


def test_json_serialization_uses_stable_unicode_key_order(
    storage: ProjectStorage,
) -> None:
    provider = storage.create(
        Provider(
            name="Stable",
            provider_type="test",
            config={"z": 1, "中文": "值", "a": 2},
        )
    )

    raw_json = storage.connection.execute(
        "SELECT config_json FROM providers WHERE id = ?", (provider.id,)
    ).fetchone()[0]

    assert raw_json == '{"a":2,"z":1,"中文":"值"}'


def test_json_serialization_keeps_clear_error_for_unserializable_values(
    storage: ProjectStorage,
) -> None:
    with pytest.raises(TypeError, match="not JSON serializable"):
        storage.create(
            Provider(
                name="Invalid",
                provider_type="test",
                config={"invalid": object()},
            )
        )

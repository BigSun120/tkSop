import sqlite3
from pathlib import Path

import pytest

from app.config import Settings, settings
from app.db import SCHEMA_VERSION, connect, get_database_path, init_db


def test_relative_database_path_uses_workspace_root(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path)
    monkeypatch.setattr(settings, "database_path", "data/test.sqlite3")

    assert get_database_path() == tmp_path / "data" / "test.sqlite3"


def test_absolute_database_path_inside_workspace_is_allowed(
    monkeypatch, tmp_path: Path
) -> None:
    workspace_root = tmp_path / "workspace"
    absolute_path = workspace_root / "absolute.sqlite3"
    monkeypatch.setattr(settings, "workspace_root", workspace_root)
    monkeypatch.setattr(settings, "database_path", str(absolute_path))

    assert get_database_path() == absolute_path.resolve()


def test_absolute_database_path_outside_workspace_is_rejected(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "outside.sqlite3"))

    with pytest.raises(ValueError, match="within workspace root"):
        get_database_path()


def test_parent_database_path_escape_is_rejected(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", "../outside.sqlite3")

    with pytest.raises(ValueError, match="within workspace root"):
        get_database_path()


def test_settings_support_workspace_and_database_environment_overrides(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TKSOP_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.setenv("TKSOP_DATABASE_PATH", "custom/database.sqlite3")

    configured = Settings()

    assert configured.workspace_root == tmp_path
    assert configured.database_path == "custom/database.sqlite3"


def test_reopened_connections_enable_foreign_keys(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(settings, "workspace_root", tmp_path / "workspace")
    monkeypatch.setattr(settings, "database_path", "state.sqlite3")

    first = connect()
    first.close()
    second = connect()
    try:
        assert second.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        second.close()


def test_old_database_is_upgraded_by_ordered_migrations(tmp_path: Path) -> None:
    database_path = tmp_path / "old.sqlite3"
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE media_assets (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            storage_path TEXT NOT NULL,
            media_type TEXT NOT NULL,
            size_bytes INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        INSERT INTO projects VALUES ('project-1', 'Legacy', '', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');
        INSERT INTO media_assets VALUES ('asset-1', 'project-1', 'old.txt', 'source/old.txt', 'text/plain', 3, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');
        """
    )

    init_db(connection)

    assert connection.execute("SELECT version FROM schema_version").fetchone()[0] == SCHEMA_VERSION
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(media_assets)")
    }
    assert {"metadata_json", "source_path", "import_mode"} <= columns
    asset = connection.execute(
        "SELECT filename, metadata_json, source_path, import_mode FROM media_assets WHERE id = 'asset-1'"
    ).fetchone()
    assert tuple(asset) == ("old.txt", "{}", None, "copy")
    connection.close()

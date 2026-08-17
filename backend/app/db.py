import sqlite3
from collections.abc import Callable
from pathlib import Path

from .config import settings


SCHEMA_VERSION = 3
Migration = Callable[[sqlite3.Connection], None]


def get_database_path() -> Path:
    workspace_root = Path(settings.workspace_root).expanduser().resolve()
    configured_path = Path(settings.database_path).expanduser()
    candidate = (
        configured_path
        if configured_path.is_absolute()
        else workspace_root / configured_path
    ).resolve()
    try:
        candidate.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError(
            f"database path must be within workspace root: {candidate}"
        ) from exc
    return candidate


def connect() -> sqlite3.Connection:
    """Open and initialize the local SQLite database."""
    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    init_db(connection)
    return connection


def _migration_1_create_tables(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS media_assets (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            storage_path TEXT NOT NULL,
            media_type TEXT NOT NULL,
            size_bytes INTEGER,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS providers (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            provider_type TEXT NOT NULL,
            config_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS voice_profiles (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            provider_id TEXT,
            name TEXT NOT NULL,
            voice_id TEXT NOT NULL,
            settings_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id),
            FOREIGN KEY (provider_id) REFERENCES providers(id)
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            messages_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS script_versions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS cover_versions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            image_path TEXT NOT NULL,
            prompt TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS render_tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            task_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
            progress REAL NOT NULL DEFAULT 0 CHECK (progress >= 0 AND progress <= 100),
            current_step TEXT,
            error_message TEXT,
            input_json TEXT NOT NULL DEFAULT '{}',
            output_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id)
        );
        """
    )


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def _migration_2_add_import_fields(connection: sqlite3.Connection) -> None:
    columns = _table_columns(connection, "media_assets")
    if "metadata_json" not in columns:
        connection.execute(
            "ALTER TABLE media_assets ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'"
        )
    if "source_path" not in columns:
        connection.execute(
            "ALTER TABLE media_assets ADD COLUMN source_path TEXT"
        )
    if "import_mode" not in columns:
        connection.execute(
            "ALTER TABLE media_assets ADD COLUMN import_mode TEXT NOT NULL DEFAULT 'copy'"
        )


def _migration_3_add_app_settings(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            provider_id TEXT PRIMARY KEY,
            config_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )


MIGRATIONS: dict[int, Migration] = {
    1: _migration_1_create_tables,
    2: _migration_2_add_import_fields,
    3: _migration_3_add_app_settings,
}


def init_db(connection: sqlite3.Connection) -> None:
    """Apply small, ordered SQLite migrations without introducing an ORM."""
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
    )
    row = connection.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
    current_version = int(row[0]) if row else 0
    if current_version > SCHEMA_VERSION:
        raise RuntimeError(
            f"database schema version {current_version} is newer than supported {SCHEMA_VERSION}"
        )

    try:
        connection.execute("BEGIN")
        for version in range(current_version + 1, SCHEMA_VERSION + 1):
            MIGRATIONS[version](connection)
            connection.execute("DELETE FROM schema_version")
            connection.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
        connection.commit()
    except Exception:
        connection.rollback()
        raise


initialize_database = init_db

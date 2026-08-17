import sqlite3
from pathlib import Path

from .config import settings


def get_database_path() -> Path:
    database_path = Path(settings.database_path)
    if database_path.is_absolute():
        return database_path
    return settings.workspace_root / database_path


def connect() -> sqlite3.Connection:
    """Open the local database connection used by later application tasks."""
    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(database_path)

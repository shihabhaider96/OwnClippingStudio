"""SQLite connection and forward-only migrations.

Migrations are numbered `.sql` files (`0001_name.sql`, `0002_name.sql`, ...). The number of the
last applied file is stored in SQLite's `PRAGMA user_version`, so there is no extra table to keep
in sync. To change the schema, add a new file; never edit one that has already shipped.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def list_migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    """Return `(version, file)` pairs sorted by version.

    Raises:
        ValueError: if a file name is malformed or versions are not 1, 2, 3, ... without gaps.
    """
    found: list[tuple[int, Path]] = []
    for path in sorted(directory.glob("*.sql")):
        match = _MIGRATION_NAME.match(path.name)
        if match is None:
            raise ValueError(f"Migration file name must look like 0001_name.sql: {path.name}")
        found.append((int(match.group(1)), path))
    for expected, (version, path) in enumerate(found, start=1):
        if version != expected:
            raise ValueError(f"Migration numbering has a gap or duplicate at {path.name}")
    return found


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the database with foreign keys on, creating the parent folder if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def migrate(connection: sqlite3.Connection, directory: Path = MIGRATIONS_DIR) -> int:
    """Apply every migration newer than the database's version and return the final version.

    Each migration runs in its own transaction together with its version bump, so a failure
    leaves the database at the previous, consistent version.
    """
    current = int(connection.execute("PRAGMA user_version").fetchone()[0])
    for version, path in list_migrations(directory):
        if version <= current:
            continue
        script = path.read_text(encoding="utf-8")
        # executescript() commits implicitly, so the transaction is written into the script.
        connection.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {version};\nCOMMIT;")
        current = version
    return current

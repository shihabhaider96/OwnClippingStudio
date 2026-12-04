"""Tests for the SQLite migration runner."""

import sqlite3
from pathlib import Path

import pytest

from app.infrastructure import database


def _tables(connection: sqlite3.Connection) -> set[str]:
    """Names of the tables in the database."""
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {row["name"] for row in rows}


def test_migrate_creates_schema_and_is_idempotent(tmp_path: Path) -> None:
    connection = database.connect(tmp_path / "jobs.db")
    first = database.migrate(connection)
    second = database.migrate(connection)
    assert first == second == len(database.list_migrations())
    assert {"jobs", "clips"} <= _tables(connection)
    assert connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    connection.close()


def test_migrate_applies_only_newer_files(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_a.sql").write_text("CREATE TABLE a (id INTEGER);")
    connection = database.connect(tmp_path / "x.db")
    assert database.migrate(connection, migrations) == 1
    (migrations / "0002_b.sql").write_text("CREATE TABLE b (id INTEGER);")
    assert database.migrate(connection, migrations) == 2
    assert {"a", "b"} <= _tables(connection)
    connection.close()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_bad.sql").write_text("CREATE TABLE ok (id INTEGER); NOT VALID SQL;")
    connection = database.connect(tmp_path / "x.db")
    with pytest.raises(Exception, match="syntax error"):
        database.migrate(connection, migrations)
    connection.close()
    reopened = database.connect(tmp_path / "x.db")
    assert reopened.execute("PRAGMA user_version").fetchone()[0] == 0
    assert "ok" not in _tables(reopened)
    reopened.close()


def test_list_migrations_rejects_gaps(tmp_path: Path) -> None:
    (tmp_path / "0002_late.sql").write_text("SELECT 1;")
    with pytest.raises(ValueError, match="gap"):
        database.list_migrations(tmp_path)

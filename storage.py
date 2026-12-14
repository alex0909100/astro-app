"""Encrypted PostgreSQL state store for the current single-service application.

This keeps the legacy document shape so existing API handlers can migrate
without losing their data model. Split it into relational tables as traffic grows.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
from cryptography.fernet import Fernet


def configured() -> bool:
    return os.getenv("USE_DATABASE_STORAGE") == "1"


def _connection():
    url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1)
    return psycopg.connect(url, connect_timeout=5)


def _cipher() -> Fernet:
    return Fernet(os.environ["ENCRYPTION_KEY"].encode())


def initialize(legacy_file: Path | None = None) -> None:
    if not configured():
        return
    with _connection() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS app_state (id INTEGER PRIMARY KEY CHECK (id = 1), encrypted_data BYTEA NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        exists = conn.execute("SELECT 1 FROM app_state WHERE id = 1").fetchone()
        if not exists:
            initial = {"users": {}, "interpretations": {}, "events": []}
            if legacy_file and legacy_file.exists():
                initial = json.loads(legacy_file.read_text(encoding="utf-8"))
            encrypted = _cipher().encrypt(json.dumps(initial, ensure_ascii=False).encode())
            conn.execute("INSERT INTO app_state(id, encrypted_data) VALUES (1, %s)", (encrypted,))


def read() -> dict:
    with _connection() as conn:
        row = conn.execute("SELECT encrypted_data FROM app_state WHERE id = 1").fetchone()
        if row is None:
            raise RuntimeError("Database state is not initialized")
        return json.loads(_cipher().decrypt(bytes(row[0])))


def write(data: dict) -> None:
    encrypted = _cipher().encrypt(json.dumps(data, ensure_ascii=False).encode())
    with _connection() as conn:
        conn.execute("UPDATE app_state SET encrypted_data = %s, updated_at = now() WHERE id = 1", (encrypted,))

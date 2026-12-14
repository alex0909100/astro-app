import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import storage


class FakeConnection:
    value = None

    def __enter__(self): return self
    def __exit__(self, *_): return False

    def execute(self, query, params=()):
        if query.startswith("CREATE TABLE"): return self
        if query.startswith("SELECT 1"): return FakeResult((1,) if self.value else None)
        if query.startswith("SELECT encrypted_data"): return FakeResult((self.value,) if self.value else None)
        if query.startswith("INSERT") or query.startswith("UPDATE"):
            self.value = params[0]
            return self
        raise AssertionError(query)


class FakeResult:
    def __init__(self, row): self.row = row
    def fetchone(self): return self.row


class StorageTests(unittest.TestCase):
    def test_legacy_data_is_encrypted_and_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / "astro_data.json"
            legacy.write_text(json.dumps({"users": {"1": {"dream": "private dream"}}}), encoding="utf-8")
            fake = FakeConnection()
            with patch.dict(os.environ, {"USE_DATABASE_STORAGE": "1", "ENCRYPTION_KEY": Fernet.generate_key().decode()}), patch.object(storage, "_connection", return_value=fake):
                storage.initialize(legacy)
                self.assertNotIn(b"private dream", fake.value)
                self.assertEqual(storage.read()["users"]["1"]["dream"], "private dream")
                storage.write({"users": {"1": {"dream": "new entry"}}})
                self.assertEqual(storage.read()["users"]["1"]["dream"], "new entry")


if __name__ == "__main__": unittest.main()

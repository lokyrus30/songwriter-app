import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from db import (
    create_session,
    get_current_variants,
    get_history,
    init_db,
    rollback_last,
    save_variant,
)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_path = os.environ.get("SQLITE_DB_PATH")
        self._db_path = str(Path(self._tmp.name) / "test_songwriter.db")
        os.environ["SQLITE_DB_PATH"] = self._db_path
        init_db()

    def tearDown(self):
        if self._old_path is None:
            os.environ.pop("SQLITE_DB_PATH", None)
        else:
            os.environ["SQLITE_DB_PATH"] = self._old_path
        self._tmp.cleanup()

    def test_create_session_and_current_variants(self):
        session_id = create_session(
            "бриф", forbidden=["дождь"], category_none=["Сезон/погода"]
        )
        save_variant(session_id, 1, "первый текст")
        save_variant(session_id, 2, "второй текст")

        self.assertEqual(
            get_current_variants(session_id),
            {1: "первый текст", 2: "второй текст"},
        )

    def test_history_keeps_all_versions(self):
        session_id = create_session("бриф")
        save_variant(session_id, 1, "v1")
        save_variant(session_id, 1, "v2")
        save_variant(session_id, 1, "v3")
        save_variant(session_id, 2, "другой слот")

        history = get_history(session_id, 1)
        self.assertEqual([item["version"] for item in history], [1, 2, 3])
        self.assertEqual([item["text"] for item in history], ["v1", "v2", "v3"])
        self.assertTrue(all("created_at" in item for item in history))
        self.assertEqual(len(get_history(session_id)), 4)

    def test_rollback_last_returns_previous_version(self):
        session_id = create_session("бриф")
        save_variant(session_id, 1, "v1")
        self.assertIsNone(rollback_last(session_id, 1))

        save_variant(session_id, 1, "v2")
        self.assertEqual(rollback_last(session_id, 1), "v1")

        save_variant(session_id, 1, "v3")
        self.assertEqual(rollback_last(session_id, 1), "v2")

    def test_data_persists_between_calls(self):
        session_id = create_session("бриф")
        save_variant(session_id, 1, "сохранённый текст")

        self.assertTrue(os.path.exists(self._db_path))
        with sqlite3.connect(self._db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM variants").fetchone()[0]
        self.assertEqual(count, 1)

        # Повторная инициализация не должна удалять данные.
        init_db()
        self.assertEqual(
            get_current_variants(session_id), {1: "сохранённый текст"}
        )


if __name__ == "__main__":
    unittest.main()

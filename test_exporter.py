import io
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from streamlit.testing.v1 import AppTest

from db import create_session, init_db, save_variant
from exporter import (
    build_export_meta,
    build_json_export,
    build_markdown,
    build_txt,
    build_zip_bundle,
    sanitize_filename,
)


class ExporterTests(unittest.TestCase):
    def test_sanitize_filename(self):
        cleaned = sanitize_filename('a\\b/c:d*e?f"g<h>i|j\x00\x1f')
        for char in '\\/:*?"<>|':
            self.assertNotIn(char, cleaned)
        self.assertNotIn("\x00", cleaned)
        self.assertNotIn("\x1f", cleaned)
        self.assertTrue(cleaned.startswith("a"))

        self.assertEqual(sanitize_filename("  Мой   файл  "), "Мой файл")
        self.assertEqual(
            sanitize_filename("Песня_1-Тест"), "Песня_1-Тест"
        )
        self.assertEqual(sanitize_filename("", "song"), "song")
        self.assertEqual(sanitize_filename("***??|", "song"), "song")

        long_name = sanitize_filename("я" * 100)
        self.assertLessEqual(len(long_name), 60)
        self.assertTrue(long_name.startswith("я"))

    def test_build_txt(self):
        self.assertEqual(build_txt("Текст песни"), "Текст песни")
        meta = {
            "exported_at": "2026-01-01T00:00:00+00:00",
            "brief": "Городская лирика",
            "provider": "auto",
            "version": "v1",
        }
        result = build_txt("Текст песни", meta, include_meta=True)
        self.assertIn("Дата: 2026-01-01", result)
        self.assertIn("Бриф: Городская лирика", result)
        self.assertIn("Версия: v1", result)
        self.assertIn("Провайдер: auto", result)
        self.assertTrue(result.endswith("Текст песни"))
        self.assertIn("\n\nТекст песни", result)

    def test_build_markdown(self):
        meta = {"exported_at": "2026-01-01", "brief": "Бриф"}
        markdown = build_markdown(
            {1: "Первый текст", 2: "Второй текст"}, meta=meta
        )
        self.assertIn("# Тексты песен", markdown)
        self.assertIn("## Вариант 1", markdown)
        self.assertIn("## Вариант 2", markdown)
        self.assertIn("---", markdown)
        self.assertIn("Первый текст", markdown)
        self.assertIn("Второй текст", markdown)
        self.assertIn("Бриф", markdown)

        one_variant = build_markdown({1: "Только один"}, meta=meta)
        self.assertIn("## Вариант 1", one_variant)
        self.assertNotIn("## Вариант 2", one_variant)
        self.assertNotIn("\n---\n", one_variant)

        no_meta = build_markdown(
            {1: "Текст"}, meta=meta, include_meta=False
        )
        self.assertNotIn("Дата:", no_meta)
        self.assertNotIn("Бриф", no_meta)

    def test_build_json_export(self):
        history = [{"slot": 1, "version": 1, "text": "Текст"}]
        raw = build_json_export(
            {1: "Первый", 2: "Второй"},
            meta={"brief": "Бриф"},
            history=history,
        )
        data = json.loads(raw)
        self.assertIn("exported_at", data)
        self.assertEqual(data["meta"], {"brief": "Бриф"})
        self.assertEqual(data["variants"], {"1": "Первый", "2": "Второй"})
        self.assertEqual(data["history"], history)
        self.assertIn("Первый", raw)
        self.assertNotIn("\\u", raw)

        without_history = json.loads(build_json_export({1: "Текст"}))
        self.assertNotIn("history", without_history)
        self.assertIn("meta", without_history)

    def test_build_zip_bundle(self):
        history = [{"slot": 1, "version": 1}]
        data = build_zip_bundle(
            {1: "Первый", 2: "Второй"},
            meta={"brief": "Бриф", "exported_at": "2026-01-01"},
            history=history,
        )
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            self.assertIn("variant_1.txt", names)
            self.assertIn("variant_2.txt", names)
            self.assertIn("both.md", names)
            self.assertIn("export.json", names)
            self.assertEqual(
                archive.read("variant_1.txt").decode("utf-8"), "Первый"
            )
            self.assertIn(
                "Второй", archive.read("both.md").decode("utf-8")
            )
            export_data = json.loads(
                archive.read("export.json").decode("utf-8")
            )
            self.assertEqual(export_data["variants"]["2"], "Второй")

        one_variant = build_zip_bundle({1: "Один"})
        with zipfile.ZipFile(io.BytesIO(one_variant)) as archive:
            names = archive.namelist()
            self.assertIn("variant_1.txt", names)
            self.assertNotIn("variant_2.txt", names)

        empty = build_zip_bundle({})
        with zipfile.ZipFile(io.BytesIO(empty)) as archive:
            names = archive.namelist()
            self.assertNotIn("variant_1.txt", names)
            self.assertIn("both.md", names)
            self.assertIn("export.json", names)

    def test_build_export_meta(self):
        meta = build_export_meta("я" * 400, provider="auto", version="v2")
        self.assertLessEqual(len(meta["brief"]), 300)
        self.assertEqual(meta["provider"], "auto")
        self.assertEqual(meta["version"], "v2")
        self.assertIn("exported_at", meta)

    def test_empty_and_partial_data(self):
        self.assertEqual(build_txt(""), "")
        self.assertIn("# Тексты песен", build_markdown({}))
        json.loads(build_json_export({}))
        build_zip_bundle({})

    def test_app_export_buttons_empty_and_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "export_ui.db")
            with mock.patch.dict(os.environ, {"SQLITE_DB_PATH": db_path}):
                init_db()
                at = AppTest.from_file("app.py", default_timeout=20)
                at.run()
                self.assertFalse(at.exception)

                empty_labels = [
                    button.label for button in at.download_button
                ]
                self.assertIn("Скачать Вариант 1 (.txt)", empty_labels)
                self.assertIn("Скачать Вариант 2 (.txt)", empty_labels)
                self.assertIn("Скачать оба варианта (.md)", empty_labels)
                self.assertIn("Скачать оба + бриф (.json)", empty_labels)
                self.assertIn("Скачать всё архивом (.zip)", empty_labels)
                self.assertTrue(
                    all(button.disabled for button in at.download_button)
                )

                session_id = create_session("Тестовый бриф")
                id1 = save_variant(session_id, 1, "Первый текст")
                id2 = save_variant(session_id, 2, "Второй текст")
                at.session_state["session_id"] = session_id
                at.session_state["session_brief"] = "Тестовый бриф"
                at.session_state["variants"] = {
                    1: "Первый текст",
                    2: "Второй текст",
                }
                at.session_state["active_version_ids"] = {
                    1: id1,
                    2: id2,
                }
                at.session_state["ui_rev"] = 1
                at.session_state["forbidden"] = []
                at.session_state["category_none"] = []
                at.run()
                self.assertFalse(at.exception)

                filled_labels = [
                    button.label for button in at.download_button
                ]
                self.assertIn("Скачать Вариант 1 (.txt)", filled_labels)
                self.assertIn("Скачать Вариант 2 (.txt)", filled_labels)
                self.assertIn("Скачать оба варианта (.md)", filled_labels)
                self.assertIn("Скачать оба + бриф (.json)", filled_labels)
                self.assertIn("Скачать всё архивом (.zip)", filled_labels)
                self.assertIn("Скачать историю (.json)", filled_labels)
                self.assertTrue(
                    all(
                        not button.disabled
                        for button in at.download_button
                        if button.label != "Скачать историю (.json)"
                    )
                )


if __name__ == "__main__":
    unittest.main()

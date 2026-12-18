import unittest

from validator import (
    build_refine_request,
    check_local_edit,
    check_refine_output,
)

SINGLE_TEXT = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)

SECOND_TEXT = (
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)

TWO_TEXTS = SINGLE_TEXT + "---\n" + SECOND_TEXT


class RefineValidatorTests(unittest.TestCase):
    def test_single_variant_without_separator(self):
        ok, reason = check_refine_output(
            SINGLE_TEXT, "Городская лирика.", "1"
        )
        self.assertTrue(ok, reason)
        self.assertEqual(reason, "ok")

    def test_two_variants_for_target_both(self):
        ok, reason = check_refine_output(
            TWO_TEXTS, "Городская лирика.", "both"
        )
        self.assertTrue(ok, reason)

    def test_extra_separator_when_editing_one_variant(self):
        ok, reason = check_refine_output(
            TWO_TEXTS, "Городская лирика.", "1"
        )
        self.assertFalse(ok)
        self.assertIn("---", reason)

    def test_changed_marker_is_rejected(self):
        ok, reason = check_refine_output(
            SINGLE_TEXT + "Изменено\n", "Городская лирика.", "1"
        )
        self.assertFalse(ok)
        self.assertIn("запрещённые пояснения", reason)

    def test_forbidden_word_is_rejected(self):
        ok, reason = check_refine_output(
            SINGLE_TEXT, "Запрещённые слова: молчать", "1"
        )
        self.assertFalse(ok)
        self.assertIn("запрещённое слово", reason)

    def test_forbidden_season_category_is_rejected(self):
        text = SINGLE_TEXT.replace("вчерашний чай", "вчерашний дождь")
        ok, reason = check_refine_output(
            text,
            "Сезон/погода: нет (запрещено)",
            "1",
        )
        self.assertFalse(ok)
        self.assertIn("сезон/погода", reason)

    def test_minimal_local_edit(self):
        old_lines = [f"строка {i}" for i in range(1, 11)]
        new_lines = old_lines.copy()
        new_lines[4] = "изменённая строка"
        ok, reason = check_local_edit(
            "\n".join(old_lines), "\n".join(new_lines)
        )
        self.assertTrue(ok, reason)

    def test_full_rebuild_is_rejected(self):
        old_text = "\n".join(f"строка {i}" for i in range(1, 11))
        new_text = "\n".join(f"другая строка {i}" for i in range(1, 11))
        ok, reason = check_local_edit(old_text, new_text)
        self.assertFalse(ok)
        self.assertIn("слишком много изменений", reason)

    def test_empty_line_deletion_is_counted(self):
        ok, reason = check_local_edit("a\n\nb\nc", "a\nb\nc")
        self.assertTrue(ok, reason)

    def test_build_refine_request_from_free_text(self):
        request = build_refine_request("1", "Сделай проще", None)
        self.assertIn("Цель правки: первый вариант.", request)
        self.assertIn("Запрос: Сделай проще", request)

    def test_build_refine_request_from_fields(self):
        request = build_refine_request(
            "both",
            "",
            {
                "Что заменить": "море на реку",
                "Запреты": "дождь, Снег",
                "Что оставить": "",
            },
        )
        self.assertIn("Цель правки: оба варианта.", request)
        self.assertIn("Что заменить: море на реку", request)
        self.assertIn("Запреты: дождь, снег", request)
        self.assertNotIn("Что оставить", request)


if __name__ == "__main__":
    unittest.main()

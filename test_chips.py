import unittest

from validator import apply_chip, check_local_edit, detect_refine_type


class ChipAndRefineTests(unittest.TestCase):
    def test_apply_chip_merges_manual_text(self):
        result = apply_chip(
            "Замени слово дом на окно в первом куплете", "Убери пафос"
        )
        self.assertEqual(
            result,
            "Замени слово дом на окно в первом куплете; Убери пафос",
        )

    def test_apply_chip_avoids_duplicates(self):
        existing = "Сделай мрачнее; Убери пафос"
        self.assertEqual(apply_chip(existing, "Убери пафос"), existing)
        self.assertEqual(
            apply_chip("СДЕЛАЙ МРАЧНЕЕ", "сделай мрачнее"),
            "СДЕЛАЙ МРАЧНЕЕ",
        )

    def test_apply_chip_on_empty_text(self):
        self.assertEqual(apply_chip("", "Сократи припев"), "Сократи припев")
        self.assertEqual(apply_chip("  ", "Убери штампы"), "Убери штампы")

    def test_detect_refine_type(self):
        self.assertEqual(detect_refine_type("Сократи припев"), "structural")
        self.assertEqual(
            detect_refine_type("Замени слово X на Y"), "local"
        )
        for request in (
            "Расширь припев",
            "Перепиши припев",
            "Перепиши куплет",
            "Усиль припев",
            "Измени настроение",
            "Сделай мрачнее",
            "Сделай светлее",
            "Сделай разговорнее",
            "Сделай образнее",
            "Убери пафос",
            "Упрости рифмы",
        ):
            self.assertEqual(
                detect_refine_type(request), "structural", request
            )
        self.assertEqual(detect_refine_type(""), "local")

    def test_structural_edit_allows_more_changes(self):
        old_lines = [f"строка {i}" for i in range(1, 11)]
        new_lines = old_lines[:4] + [
            f"новая строка {i}" for i in range(1, 7)
        ]
        old_text = "\n".join(old_lines)
        new_text = "\n".join(new_lines)

        ok, reason = check_local_edit(
            old_text, new_text, request="Сократи припев"
        )
        self.assertTrue(ok, reason)

        ok, reason = check_local_edit(
            old_text, new_text, request="Замени слово X на Y"
        )
        self.assertFalse(ok)
        self.assertIn("слишком много изменений", reason)

        ok, reason = check_local_edit(old_text, new_text)
        self.assertFalse(ok)

    def test_structural_edit_still_rejects_full_rebuild(self):
        old_text = "\n".join(f"строка {i}" for i in range(1, 11))
        new_text = "\n".join(f"другая строка {i}" for i in range(1, 11))
        ok, reason = check_local_edit(
            old_text, new_text, request="Сократи припев"
        )
        self.assertFalse(ok)
        self.assertIn("слишком много изменений", reason)


if __name__ == "__main__":
    unittest.main()

import unittest

from validator import check_two_texts, extract_forbidden

VALID_TEXT = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "---\n"
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)


class ValidatorTests(unittest.TestCase):
    def test_valid_two_texts(self):
        ok, reason = check_two_texts(VALID_TEXT, "Городская лирика.")
        self.assertTrue(ok, reason)
        self.assertEqual(reason, "ok")

    def test_forbidden_markup(self):
        text = VALID_TEXT.replace(
            "Я вышел из дома в четыре утра,\n",
            "[Verse]\nЯ вышел из дома в четыре утра,\n",
        )
        ok, reason = check_two_texts(text, "Городская лирика.")
        self.assertFalse(ok)
        self.assertIn("[Verse]", reason)

    def test_single_variant(self):
        text = VALID_TEXT.split("\n---\n")[0]
        ok, reason = check_two_texts(text, "Городская лирика.")
        self.assertFalse(ok)
        self.assertIn("---", reason)

    def test_forbidden_word(self):
        brief = "Городская лирика.\nЗапрещённые слова: молчать, чай"
        ok, reason = check_two_texts(VALID_TEXT, brief)
        self.assertFalse(ok)
        self.assertIn("запрещённое слово", reason)

    def test_similar_variants(self):
        variant = (
            "Сосед включает свет на кухне,\n"
            "Остывает чай в стакане,\n"
            "За окном шумит трамвай,\n"
            "И никто не говорит мне «привет».\n"
        )
        text = variant + "---\n" + variant
        ok, reason = check_two_texts(text, "Городская лирика.")
        self.assertFalse(ok)
        self.assertIn("слишком похожи", reason)

    def test_extract_forbidden(self):
        brief = "Тема: осень\nЗапрещённые слова: Море, Лес\nСлова: еще"
        self.assertEqual(extract_forbidden(brief), ["море", "лес"])


if __name__ == "__main__":
    unittest.main()

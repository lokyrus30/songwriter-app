import unittest

from validator import build_brief, check_two_texts, extract_forbidden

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

    def test_build_brief_free_input(self):
        text = "Маленький город, последний автобус."
        self.assertEqual(build_brief(text), text)

    def test_build_brief_structured_markers_and_empty(self):
        fields = {
            "Тема": "",
            "Сезон/погода": "не  нужно",
            "Запрещённые слова": "дождь, снег",
        }
        brief = build_brief(fields)
        self.assertIn("Сезон/погода: нет (запрещено)", brief)
        self.assertNotIn("Тема:", brief)
        self.assertIn("Запрещённые слова: дождь, снег", brief)

    def test_season_none_blocks_autumn_and_rain(self):
        brief = build_brief({"Сезон/погода": "нет"})
        text = VALID_TEXT.replace(
            "Я вышел из дома в четыре утра,",
            "Осенью я вышел из дома в четыре утра,",
        )
        ok, reason = check_two_texts(text, brief)
        self.assertFalse(ok)
        self.assertEqual(
            reason, "нарушен запрет категории сезон/погода: найдено 'осенью'"
        )


if __name__ == "__main__":
    unittest.main()

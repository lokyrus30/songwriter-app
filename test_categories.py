import unittest

from validator import (
    build_brief,
    check_forbidden_categories,
    check_refine_output,
    check_two_texts,
    normalize_field_key,
)

VALID_SECOND = (
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)

SCENE_TEXT = (
    "Я жду на остановке у ворот,\n"
    "В кармане ключ от чужой двери.\n"
    "Прохожий сказал, что автобус ушёл,\n"
    "И надо ещё немного подождать.\n"
    "---\n"
    + VALID_SECOND
)


class CategoryTests(unittest.TestCase):
    def test_normalize_field_key_aliases(self):
        cases = {
            "сезон": "season_weather",
            "сезонность": "season_weather",
            "погода": "season_weather",
            "сезон/погода": "season_weather",
            "время": "time_of_day",
            "время суток": "time_of_day",
            "сутки": "time_of_day",
            "сцена": "scene",
            "место": "scene",
            "локация": "scene",
            "детали": "details",
            "предметы": "details",
            "реквизит": "details",
            "жанр": "genre",
            "тема": "theme",
            "настроение": "mood",
            "герой": "hero",
            "движение": "movement",
        }
        for alias, expected in cases.items():
            self.assertEqual(normalize_field_key(alias), expected)

    def test_none_markers_make_category_forbidden(self):
        markers = (
            "нет",
            "не нужно",
            "-",
            "×",
            "x",
            "без",
            "не указывать",
            "n/a",
        )
        for marker in markers:
            brief = build_brief({"Сезон/погода": marker})
            self.assertIn("Сезон/погода: нет (запрещено)", brief)

        brief = build_brief({"time_of_day": "x"})
        self.assertIn("Время суток: нет (запрещено)", brief)

    def test_season_none_blocks_autumn_and_rain(self):
        brief = build_brief({"Сезон/погода": "нет"})
        for text, expected_word in (("Наступила осень.", "осень"), ("Пошёл дождь.", "дождь")):
            ok, reason = check_forbidden_categories(text, brief)
            self.assertFalse(ok)
            self.assertIn("сезон/погода", reason)
            self.assertIn(expected_word, reason)

    def test_time_of_day_none_blocks_night_morning_dawn(self):
        brief = build_brief({"Время суток": "нет"})
        for word in ("ночь", "утро", "рассвет"):
            ok, reason = check_forbidden_categories(word, brief)
            self.assertFalse(ok)
            self.assertIn("время суток", reason)

    def test_scene_none_blocks_stop_entrance_window(self):
        brief = build_brief({"Сцена": "нет"})
        for word in ("остановка", "подъезд", "окно"):
            ok, reason = check_forbidden_categories(word, brief)
            self.assertFalse(ok)
            self.assertIn("сцена", reason)

    def test_theme_override_allows_explicit_word(self):
        brief = build_brief(
            {"Тема": "дождь в городе", "Сезон/погода": "нет"}
        )
        ok, reason = check_forbidden_categories(
            "За окном идёт дождь", brief
        )
        self.assertTrue(ok, reason)

        ok, reason = check_forbidden_categories("Дождь и снег", brief)
        self.assertFalse(ok)
        self.assertIn("снег", reason)

    def test_details_override_and_details_none(self):
        brief = build_brief(
            {"Детали": "дождь на стекле", "Сезон/погода": "нет"}
        )
        ok, reason = check_forbidden_categories("За стеклом дождь", brief)
        self.assertTrue(ok, reason)

        brief = build_brief({"Детали": "нет"})
        ok, reason = check_forbidden_categories("Чашка чая на столе", brief)
        self.assertFalse(ok)
        self.assertIn("детали", reason)

    def test_empty_field_does_not_block(self):
        brief = build_brief({"Сезон/погода": ""})
        self.assertEqual(brief, "")
        ok, reason = check_forbidden_categories("Осень и дождь", brief)
        self.assertTrue(ok, reason)

    def test_check_two_texts_uses_expanded_category(self):
        brief = build_brief({"Сцена": "нет"})
        ok, reason = check_two_texts(SCENE_TEXT, brief)
        self.assertFalse(ok)
        self.assertIn("сцена", reason)

    def test_check_refine_output_uses_expanded_category(self):
        text = (
            "Я вышел из дома ночью в четыре часа,\n"
            "На кухне остыл вчерашний чай.\n"
            "Сосед закрывает замок на два оборота,\n"
            "И город опять начинает молчать.\n"
        )
        brief = build_brief({"Время суток": "нет"})
        ok, reason = check_refine_output(text, brief, "1")
        self.assertFalse(ok)
        self.assertIn("время суток", reason)


if __name__ == "__main__":
    unittest.main()

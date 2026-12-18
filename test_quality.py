import unittest

from validator import (
    check_refine_output,
    check_two_texts,
    find_cliches,
    find_internal_repeats,
)

VALID_FIRST = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)

VALID_SECOND = (
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)

CLICHE_FIRST = (
    "Я вышел из дома в четыре утра,\n"
    "В сердце боль, но я иду вперёд.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)

NORMAL_CHORUS_TWO = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "---\n"
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "\n"
    "Я еду туда, где асфальт и стекло,\n"
    "Хранят отражение жёлтого утра.\n"
    "\n"
    "Я еду туда, где асфальт и стекло,\n"
    "Хранят отражение жёлтого утра.\n"
)

BAD_RHYME_FIRST = (
    "Мы вышли из дома на рассвете,\n"
    "И ветер гнал за окном года,\n"
    "Оставили мы старые песни,\n"
    "И не вернуть эти года.\n"
)

OLD_WITH_CLICHE = CLICHE_FIRST

NEW_WITH_CLICHE = (
    "Я вышел из дома в четыре утра,\n"
    "В сердце боль, но я иду вперёд.\n"
    "Душа поёт, и замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)


class QualityValidatorTests(unittest.TestCase):
    def test_find_cliches(self):
        text = "ОГОНЬ   В ГЛАЗАХ, В СЕРДЦЕ БОЛЬ. Душа поет."
        found = find_cliches(text)
        self.assertIn("огонь в глазах", found)
        self.assertIn("в сердце боль", found)
        self.assertIn("душа поёт", found)

    def test_check_two_texts_blocks_cliches(self):
        text = CLICHE_FIRST + "---\n" + VALID_SECOND
        ok, reason = check_two_texts(text, "Городская лирика.")
        self.assertFalse(ok)
        self.assertIn("убери штампы", reason)
        self.assertIn("в сердце боль", reason)

    def test_find_internal_repeats_catches_same_rhyme_word(self):
        reasons = find_internal_repeats(BAD_RHYME_FIRST)
        self.assertTrue(reasons)
        self.assertTrue(any("года" in reason for reason in reasons))

    def test_check_two_texts_blocks_same_rhyme_word(self):
        text = BAD_RHYME_FIRST + "---\n" + VALID_SECOND
        ok, reason = check_two_texts(text, "Городская лирика.")
        self.assertFalse(ok)
        self.assertIn("слишком много повторов рифм/строк", reason)

    def test_normal_chorus_passes(self):
        ok, reason = check_two_texts(NORMAL_CHORUS_TWO, "Городская лирика.")
        self.assertTrue(ok, reason)
        self.assertEqual(find_internal_repeats(VALID_FIRST), [])

    def test_five_identical_lines_are_flagged(self):
        text = "Одна и та же строка,\n" * 5
        reasons = find_internal_repeats(text)
        self.assertTrue(any("подряд 5 раз" in reason for reason in reasons))

    def test_refine_allows_old_and_requested_cliches(self):
        ok, reason = check_refine_output(
            OLD_WITH_CLICHE, "Городская лирика.", "1"
        )
        self.assertFalse(ok)

        ok, reason = check_refine_output(
            OLD_WITH_CLICHE,
            "Городская лирика.",
            "1",
            old_texts={1: OLD_WITH_CLICHE},
        )
        self.assertTrue(ok, reason)

        ok, reason = check_refine_output(
            NEW_WITH_CLICHE,
            "Городская лирика.",
            "1",
            old_texts={1: OLD_WITH_CLICHE},
        )
        self.assertFalse(ok)
        self.assertIn("убери штампы: душа поёт", reason)

        ok, reason = check_refine_output(
            NEW_WITH_CLICHE,
            "Городская лирика.",
            "1",
            old_texts={1: OLD_WITH_CLICHE},
            refine_request="Добавь фразу «душа поёт»",
        )
        self.assertTrue(ok, reason)


if __name__ == "__main__":
    unittest.main()

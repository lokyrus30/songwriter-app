import json
import tempfile
import unittest
from pathlib import Path

from validator import (
    check_refine_output,
    check_two_texts,
    find_plagiarism,
    load_known_ngrams,
    normalize_tokens,
)

KNOWN = load_known_ngrams()

ORIGINAL_TWO_TEXTS = (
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

PLAGIARIZED_TWO_TEXTS = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "---\n"
    "Twinkle, twinkle, little star, how I wonder what you are.\n"
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)

SHORT_MATCH_TWO_TEXTS = (
    "Во поле береза стояла,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "---\n"
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)


class PlagiarismTests(unittest.TestCase):
    def test_demo_base_is_loaded(self):
        self.assertTrue(KNOWN)

    def test_explicit_insertion_is_detected(self):
        hit, reason = find_plagiarism(PLAGIARIZED_TWO_TEXTS, KNOWN)
        self.assertTrue(hit)
        self.assertIn("найдено совпадение", reason)

        ok, reason = check_two_texts(
            PLAGIARIZED_TWO_TEXTS, "Городская лирика."
        )
        self.assertFalse(ok)
        self.assertIn("совпадение", reason)

    def test_original_text_is_clean(self):
        hit, reason = find_plagiarism(ORIGINAL_TWO_TEXTS, KNOWN)
        self.assertFalse(hit)
        self.assertEqual(reason, "ok")

        ok, reason = check_two_texts(
            ORIGINAL_TWO_TEXTS, "Городская лирика."
        )
        self.assertTrue(ok, reason)

    def test_normalization_handles_case_punctuation_and_yo(self):
        text = "ВО ПОЛЕ, БЕРЕЗА СТОЯЛА; ВО ПОЛЕ КУДРЯВАЯ СТОЯЛА!!"
        hit, reason = find_plagiarism(text, KNOWN)
        self.assertTrue(hit)
        self.assertIn("во поле береза стояла", reason)

    def test_normalize_tokens(self):
        self.assertEqual(
            normalize_tokens("Ёлка, счастье! Hello-world"),
            ["елка", "счастье", "hello", "world"],
        )

    def test_short_match_is_not_blocked(self):
        hit, reason = find_plagiarism(SHORT_MATCH_TWO_TEXTS, KNOWN)
        self.assertFalse(hit)

        ok, reason = check_two_texts(
            SHORT_MATCH_TWO_TEXTS, "Городская лирика."
        )
        self.assertTrue(ok, reason)

    def test_empty_base_does_not_block(self):
        hit, reason = find_plagiarism(PLAGIARIZED_TWO_TEXTS, set())
        self.assertFalse(hit)

        ok, reason = check_two_texts(
            PLAGIARIZED_TWO_TEXTS,
            "Городская лирика.",
            known_ngrams=set(),
        )
        self.assertTrue(ok, reason)

    def test_refine_output_checks_plagiarism(self):
        text = (
            "Twinkle, twinkle, little star, how I wonder what you are.\n"
            "На кухне остыл вчерашний чай,\n"
            "Сосед закрывает замок на два оборота,\n"
            "И город опять начинает молчать.\n"
        )
        ok, reason = check_refine_output(text, "Городская лирика.", "1")
        self.assertFalse(ok)
        self.assertIn("совпадение", reason)

    def test_missing_demo_file_returns_empty_set(self):
        self.assertEqual(load_known_ngrams("/nonexistent/known.json"), set())

    def test_word_array_format_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "known.json"
            path.write_text(
                json.dumps([["one", "two", "three", "four", "five"]]),
                encoding="utf-8",
            )
            known = load_known_ngrams(str(path))
        self.assertIn(("one", "two", "three", "four", "five"), known)


if __name__ == "__main__":
    unittest.main()

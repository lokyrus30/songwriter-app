import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from validator import (
    check_refine_output,
    check_two_texts,
    find_plagiarism,
    light_stem,
    load_known_ngrams,
    normalize_tokens,
)

KNOWN = load_known_ngrams()

CLEAN_FIRST = (
    "Я вышел из дома в четыре утра,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)

CLEAN_SECOND = (
    "В трамвае номер семь пахнет дождём,\n"
    "Билет проверяет усталый кондуктор.\n"
    "Я еду туда, где асфальт и стекло\n"
    "Хранят отражение жёлтого утра.\n"
)

CLEAN_TWO_TEXTS = CLEAN_FIRST + "---\n" + CLEAN_SECOND

PLAGIARIZED_FIRST = (
    "Я вышел из дома в четыре утра,\n"
    "Дождь стучит по крыше старого,\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
)

PLAGIARIZED_TWO_TEXTS = PLAGIARIZED_FIRST + "---\n" + CLEAN_SECOND

SHORT_MATCH_TWO_TEXTS = (
    "Дождь стучит по крыше,\n"
    "На кухне остыл вчерашний чай.\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать.\n"
    "---\n"
    + CLEAN_SECOND
)

REFINE_BAD_TEXT = (
    "Дождь стучит по крыше старого,\n"
    "Сосед закрывает замок на два оборота,\n"
    "И город опять начинает молчать,\n"
    "И я иду по тихой улице домой.\n"
)


class PlagiarismTests(unittest.TestCase):
    def test_demo_base_has_new_structure(self):
        self.assertTrue(KNOWN["exact"])
        self.assertTrue(KNOWN["stemmed"])
        self.assertTrue(KNOWN["sources"])
        self.assertGreaterEqual(KNOWN["n"], 4)

    def test_exact_match_is_blocked_with_source_and_fragment(self):
        hit, reason = find_plagiarism(
            "дождь стучит по крыше старого", KNOWN
        )
        self.assertTrue(hit)
        self.assertIn("источник: 'Демо-песня 1'", reason)
        self.assertIn("дождь стучит по крыше старого", reason)

        ok, reason = check_two_texts(
            PLAGIARIZED_TWO_TEXTS, "Городская лирика."
        )
        self.assertFalse(ok)
        self.assertIn("источник: 'Демо-песня 1'", reason)
        self.assertIn("дождь стучит по крыше старого", reason)

    def test_original_text_is_clean(self):
        hit, reason = find_plagiarism(CLEAN_TWO_TEXTS, KNOWN)
        self.assertFalse(hit)
        self.assertEqual(reason, "ok")

        ok, reason = check_two_texts(
            CLEAN_TWO_TEXTS, "Городская лирика."
        )
        self.assertTrue(ok, reason)

    def test_normalization_handles_case_punctuation_and_yo(self):
        text = "ЖЁЛТЫЙ, ЛИСТ!!! упал на край"
        hit, reason = find_plagiarism(text, KNOWN)
        self.assertTrue(hit)
        self.assertIn("источник: 'Демо-песня 12'", reason)
        self.assertIn("желтый лист упал на край", reason)

    def test_normalize_tokens(self):
        self.assertEqual(
            normalize_tokens("Ёлка, счастье! Hello-world"),
            ["елка", "счастье", "hello", "world"],
        )

    def test_light_stem(self):
        self.assertEqual(light_stem("дождя"), light_stem("дождь"))
        self.assertEqual(light_stem("листья"), light_stem("листьев"))
        self.assertEqual(light_stem("falling"), light_stem("falls"))

    def test_stemming_variations_are_detected(self):
        hit, reason = find_plagiarism(
            "дождя стучит по крыше старого", KNOWN
        )
        self.assertTrue(hit)
        self.assertIn("источник: 'Демо-песня 1'", reason)
        self.assertIn("дождя стучит по крыше старого", reason)

        hit, reason = find_plagiarism(
            "листьев кружатся над мокрой дорогой", KNOWN
        )
        self.assertTrue(hit)
        self.assertIn("источник: 'Демо-песня 31'", reason)

    def test_short_match_is_not_blocked(self):
        hit, reason = find_plagiarism("дождь стучит по крыше", KNOWN)
        self.assertFalse(hit)

        ok, reason = check_two_texts(
            SHORT_MATCH_TWO_TEXTS, "Городская лирика."
        )
        self.assertTrue(ok, reason)

    def test_empty_or_missing_base_does_not_block(self):
        hit, reason = find_plagiarism(
            "дождь стучит по крыше старого", {}
        )
        self.assertFalse(hit)

        hit, reason = find_plagiarism(
            "дождь стучит по крыше старого", set()
        )
        self.assertFalse(hit)

        known = load_known_ngrams("/nonexistent/known.json")
        self.assertFalse(known["exact"])
        self.assertFalse(known["stemmed"])

        ok, reason = check_two_texts(
            PLAGIARIZED_TWO_TEXTS,
            "Городская лирика.",
            known_ngrams={},
        )
        self.assertTrue(ok, reason)

    def test_refine_new_match_blocked_and_old_match_allowed(self):
        ok, reason = check_refine_output(
            REFINE_BAD_TEXT, "Городская лирика.", "1"
        )
        self.assertFalse(ok)
        self.assertIn("источник: 'Демо-песня 1'", reason)
        self.assertIn("дождь стучит по крыше старого", reason)

        ok, reason = check_refine_output(
            REFINE_BAD_TEXT,
            "Городская лирика.",
            "1",
            old_texts={1: REFINE_BAD_TEXT},
        )
        self.assertTrue(ok, reason)

        ok, reason = check_refine_output(
            REFINE_BAD_TEXT,
            "Городская лирика.",
            "1",
            old_texts={1: CLEAN_FIRST},
        )
        self.assertFalse(ok)

    def test_old_format_and_word_arrays_are_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "known.json"
            path.write_text(
                json.dumps(["one two three four five six"]),
                encoding="utf-8",
            )
            known = load_known_ngrams(str(path))
            self.assertIn(
                ("one", "two", "three", "four", "five"), known["exact"]
            )
            self.assertFalse(known["sources"])
            hit, reason = find_plagiarism(
                "one two three four five", known
            )
            self.assertTrue(hit)
            self.assertNotIn("источник", reason)
            self.assertIn("one two three four five", reason)

            path_arrays = Path(tmp) / "known_arrays.json"
            path_arrays.write_text(
                json.dumps([["one", "two", "three", "four", "five"]]),
                encoding="utf-8",
            )
            known_arrays = load_known_ngrams(str(path_arrays))
            self.assertIn(
                ("one", "two", "three", "four", "five"),
                known_arrays["exact"],
            )

    def test_env_override_ngram_n_minimum_four(self):
        with mock.patch.dict(
            os.environ, {"PLAGIARISM_NGRAM_N": "4"}, clear=False
        ):
            known = load_known_ngrams()
            self.assertEqual(known["n"], 4)
            hit, reason = find_plagiarism("дождь стучит по крыше", known)
            self.assertTrue(hit)
            self.assertIn("из 4 слов", reason)

        with mock.patch.dict(
            os.environ, {"PLAGIARISM_NGRAM_N": "2"}, clear=False
        ):
            known = load_known_ngrams()
            self.assertEqual(known["n"], 4)


if __name__ == "__main__":
    unittest.main()

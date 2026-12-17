#!/usr/bin/env python3
"""route.py: Parakeet's language decides, Finnish and Cyrillic go to Whisper, and a failed Whisper falls back."""

import sys
import unittest
from pathlib import Path

# CI runs the tests with python3 -I, which leaves the script's own folder off the path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import route  # noqa: E402


class Route(unittest.TestCase):
    def test_english_stays_parakeet(self):
        text = "Please check the pull request on GitHub and run the unit tests before merging."
        self.assertFalse(route.needs_whisper(text))
        self.assertEqual(route.choose(text, "Tarkista pull request."), (text, "parakeet"))

    def test_finnish_goes_to_whisper(self):
        self.assertTrue(route.needs_whisper("Avaa Night Drivein asetukset ja vaihda teemomaksi."))
        self.assertEqual(route.choose("Avaa Night Drivein asetukset.", " Avaa Nightdriven asetukset. "),
                         ("Avaa Nightdriven asetukset.", "whisper"))

    def test_cyrillic_goes_to_whisper(self):
        self.assertTrue(route.needs_whisper("Тесты."))
        self.assertEqual(route.choose("Тесты.", "Testi."), ("Testi.", "whisper"))

    def test_whisper_failed(self):
        # Finnish in Latin letters: Parakeet's own text is still fit to type
        self.assertEqual(route.choose("Avaa asetukset nyt.", None), ("Avaa asetukset nyt.", "parakeet-fallback"))
        # Cyrillic: nothing fit, the caller falls back to the int8 model
        self.assertEqual(route.choose("Тесты.", None), (None, "none"))
        self.assertEqual(route.choose("Тесты.", "Тесты."), (None, "none"))

    def test_silence(self):
        self.assertFalse(route.needs_whisper("  "))
        self.assertEqual(route.choose("", "Kiitos katsomisesta!"), ("", "parakeet"))

    def test_word_boundaries(self):
        # "se" inside an English word isn't Finnish
        self.assertFalse(route.finnish("Close the session and send it."))
        self.assertTrue(route.finnish("Lähetä se."))
        # "on" is English too (#3814's part 07 went to Whisper, which translated it)
        self.assertFalse(route.finnish("Please check the pull request on GitHub."))


if __name__ == "__main__":
    unittest.main()

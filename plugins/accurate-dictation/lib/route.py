"""route.py: which model's text a dictation gets (Accurate Dictation, README.md).

Parakeet (full) hears every dictation first and decides the language: its English is far better than Whisper's (WER
3 % against 74 % in #3814's test), as Whisper hears a Finn's English as Finnish (p 0.97) and translates it. Finnish,
and anything Parakeet wrote in Cyrillic (it does that to short Finnish words, #1946), goes to Whisper with -l fi.
Pure functions, no models: server.py calls them, route_test.py tests them."""

import re

# Finnish letters, or one of its most common short words: enough for a dictation of a few words. A single English
# word that is also Finnish ("se", "ja") is rare in English speech; "on" is too common in English to be one of them.
FINNISH = re.compile(r"[äöå]|\b(ja|ei|että|kun|mutta|se|tämä|tuo|tee|avaa|aja|ole|olen|jos|vai|niin|myös|kanssa|"
                     r"mikä|miksi|missä|onko|voisitko|saisitko|laita|lisää|poista|nyt|sitten|vielä|kaikki|tässä)\b",
                     re.I)
CYRILLIC = re.compile(r"[\u0400-\u04ff]")


def finnish(text):
    return bool(FINNISH.search(text))


def cyrillic(text):
    return bool(CYRILLIC.search(text))


def needs_whisper(parakeet_text):
    """True when Parakeet's text is Finnish or Cyrillic: Whisper's text is the one to type. Nothing heard needs none
    (Whisper makes up a sentence for silence)."""
    t = parakeet_text.strip()
    return bool(t) and (finnish(t) or cyrillic(t))


def choose(parakeet_text, whisper_text):
    """The text to type and where it came from: (text, route). whisper_text is None when Whisper failed or wasn't
    asked. Returns (None, "none") when neither is fit to type: Parakeet's Cyrillic with no Whisper, so the caller
    falls back to the int8 model, which keeps Finnish in Latin letters."""
    p = parakeet_text.strip()
    if not needs_whisper(p):
        return p, "parakeet"
    w = (whisper_text or "").strip()
    if w and not cyrillic(w):
        return w, "whisper"
    if cyrillic(p):
        return None, "none"
    return p, "parakeet-fallback"

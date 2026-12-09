#!/usr/bin/env python3
"""A message's whole text for a forward and a reply's quote (textparts.py, #4923). Each case once lost text: Apple
Mail's text, picture, text was cut at the picture, and a message forwarded as an attachment left its text out."""

import sys
import unittest
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402
import textparts  # noqa: E402


def apple():
    """Text, a picture shown inline, more text: one multipart/mixed, as Apple Mail sends it."""
    msg = EmailMessage()
    msg["From"], msg["Subject"] = "a@example.com", "Photo"
    msg.set_content("Before the picture")
    msg.add_attachment(b"\x89PNG", maintype="image", subtype="png", filename="photo.png", disposition="inline")
    msg.add_attachment("After the picture", subtype="plain", disposition="inline")
    return msg


class FromFile(unittest.TestCase):
    def test_text_picture_text(self):
        text = compose.body_text(apple())
        self.assertIn("Before the picture", text)
        self.assertIn("After the picture", text)
        self.assertLess(text.index("Before"), text.index("After"))

    def test_alternative_takes_one_form(self):
        msg = EmailMessage()
        msg.set_content("Plain form")
        msg.add_alternative("<p>HTML form</p>", subtype="html")
        self.assertEqual(compose.body_text(msg).strip(), "Plain form")

    def test_html_only(self):
        msg = EmailMessage()
        msg.set_content("<p>Hei&nbsp;Jari</p><p>Second</p>", subtype="html")
        self.assertEqual(compose.body_text(msg), "Hei Jari\n\nSecond")

    def test_html_piece_between_plain(self):
        msg = EmailMessage()
        msg.set_content("One")
        msg.add_attachment("<p>Two</p>", subtype="html", disposition="inline")
        msg.add_attachment("Three", subtype="plain", disposition="inline")
        self.assertEqual(compose.body_text(msg), "One\n\nTwo\n\nThree")

    def test_attached_text_file_isnt_text(self):
        msg = EmailMessage()
        msg.set_content("Body")
        msg.add_attachment("secret notes", subtype="plain", filename="notes.txt")
        self.assertEqual(compose.body_text(msg).strip(), "Body")

    def test_forwarded_message(self):
        inner = apple()
        outer = EmailMessage()
        outer.set_content("See below")
        outer.add_attachment(inner, filename="photo.eml")
        text = compose.body_text(outer)
        self.assertIn("See below", text)
        self.assertIn(textparts.FORWARDED + "\nFrom: a@example.com\nSubject: Photo\n\nBefore the picture", text)
        self.assertIn("After the picture", text)

    def test_encoded_forwarded_message(self):
        # add_attachment writes an .eml base64, as Mail sends one: its text, not the code
        outer = EmailMessage()
        outer.set_content("See below")
        outer.add_attachment(b"From: a@example.com\nSubject: Hi\n\nInner text\n", "message", "rfc822",
                             filename="hi.eml")
        outer = message_from_bytes(outer.as_bytes(), policy=policy.default)
        text = compose.body_text(outer)
        self.assertIn(textparts.FORWARDED + "\nFrom: a@example.com\nSubject: Hi\n\nInner text", text)
        self.assertNotIn("RnJvbT", text)

    def test_draft_leaves_attached_message_out(self):
        # A draft's .eml is a file the user attached: in its text, each save and resume added it again
        outer = EmailMessage()
        outer.set_content("My text")
        outer.add_attachment(b"From: a@example.com\n\nInner\n", "message", "rfc822", filename="hi.eml")
        outer = message_from_bytes(outer.as_bytes(), policy=policy.default)
        self.assertEqual(compose.body_text(outer, forwards=False).strip(), "My text")


class FromJson(unittest.TestCase):
    """notmuch show's JSON, as Claude's tools (browse.py, suggest.py) read it."""

    def test_mixed(self):
        body = [{"content-type": "multipart/mixed", "content": [
            {"content-type": "text/plain", "content": "First"},
            {"content-type": "image/jpeg", "filename": "a.jpg", "content-disposition": "inline"},
            {"content-type": "text/plain", "content": "Second"}]}]
        self.assertEqual(compose.plain_text(body), "First\n\nSecond")

    def test_html_without_content(self):
        # notmuch show without --include-html gives an HTML part no content: the plain parts still come
        body = [{"content-type": "multipart/alternative", "content": [
            {"content-type": "text/plain", "content": "Plain"}, {"content-type": "text/html"}]}]
        self.assertEqual(compose.plain_text(body), "Plain")


if __name__ == "__main__":
    unittest.main()

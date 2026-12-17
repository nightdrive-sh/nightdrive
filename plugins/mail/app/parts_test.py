#!/usr/bin/env python3
"""A message's text and attachments as the read view gets them (parts.js, #4715). Before it, Notmuch.qml's collect()
showed only the first text part: a message forwarded as an attachment (message/rfc822) showed nothing of itself and
had no files, text after a picture in multipart/mixed was gone, and a PDF with a Content-ID in multipart/related had
no button. The bodies here are notmuch's JSON for such messages; with notmuch installed, the same messages are also
indexed in a throwaway database, read through parts.js, and each file's part number gives its own bytes back.
Run with `.github/ci/check.py --test plugins/mail/app/parts_test.py`."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")
NOTMUCH = shutil.which("notmuch")

# Html.text stands in as a tag stripper: what matters here is where the HTML-only text goes
RUN_NODE = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const P = new Function(src + "; return { collect }")()
const toText = h => "TEXT(" + h.replace(/<[^>]*>/g, "") + ")"
const out = {}
for (const [k, body] of Object.entries(JSON.parse(fs.readFileSync(0, "utf8")))) out[k] = P.collect(body, toText)
console.log(JSON.stringify(out))
"""


def collect(bodies):
    run = subprocess.run([NODE, "-e", RUN_NODE, str(HERE / "parts.js")], capture_output=True, text=True,
                         input=json.dumps(bodies), timeout=60)
    if run.returncode:
        raise AssertionError(run.stderr)
    return json.loads(run.stdout)


def text(id, content, type="text/plain"):
    return {"id": id, "content-type": type, "content": content}


def multi(id, type, *content):
    return {"id": id, "content-type": "multipart/" + type, "content": list(content)}


def attached(id, type, name, length=10, **extra):
    return {"id": id, "content-type": type, "content-disposition": "attachment", "filename": name,
            "content-length": length, **extra}


# notmuch's JSON, as `notmuch show --format=json` gave it for these messages
BODIES = {
    "forwarded": [multi(1, "mixed",
        text(2, "Outer text\n"),
        attached(3, "image/png", "pic.png", 5),
        {"id": 4, "content-type": "message/rfc822", "content-disposition": "attachment", "content": [{
            "headers": {"Subject": "Inner one", "From": "a@x", "To": "b@x", "Date": "Mon, 01 Jan 2024 10:00:00 +0000"},
            "body": [multi(5, "mixed", text(6, "Inner text\n"), attached(7, "application/pdf", "in.pdf", 9))]}]})],
    "text_after_picture": [multi(1, "mixed",
        text(2, "Before the picture\n"),
        {"id": 3, "content-type": "image/jpeg", "content-disposition": "inline", "filename": "IMG_1.jpg",
         "content-length": 100},
        text(4, "After the picture\n"))],
    "html_in_the_middle": [multi(1, "mixed",
        text(2, "Plain first\n"),
        attached(3, "image/png", "a.png"),
        text(4, "<p>HTML after</p>", "text/html"))],
    "related_pdf": [multi(1, "related",
        text(2, '<p>See <img src="cid:logo"></p>', "text/html"),
        {"id": 3, "content-type": "image/png", "content-id": "logo", "filename": "logo.png", "content-length": 50},
        {"id": 4, "content-type": "application/pdf", "content-id": "doc", "filename": "Invoice.pdf",
         "content-length": 70})],
    "alternative": [multi(1, "alternative", text(2, "Plain version\n"), text(3, "<p>HTML version</p>", "text/html"))],
    "alternative_then_text": [multi(1, "mixed",
        multi(2, "alternative", text(3, "Part one\n"), text(4, "<p>Part one</p>", "text/html")),
        attached(5, "application/pdf", "x.pdf"),
        multi(6, "alternative", text(7, "Part two\n"), text(8, "<p>Part two</p>", "text/html")))],
    "named_text_after": [multi(1, "mixed", text(2, "Body\n"),
        {"id": 3, "content-type": "text/plain", "filename": "notes.txt", "content": "file text", "content-length": 9})],
    "invite": [multi(1, "alternative", text(2, "Invited\n"), text(3, "BEGIN:VCALENDAR", "text/calendar"))],
}


@unittest.skipUnless(NODE, "needs node")
class Collect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = collect(BODIES)

    def names(self, k):
        return [f["name"] for f in self.out[k]["files"]]

    def test_forwarded_message_shows_with_its_files(self):
        r = self.out["forwarded"]
        self.assertIn("Outer text", r["plain"])
        self.assertIn("---------- Forwarded message ----------\nFrom: a@x\n", r["plain"])
        self.assertIn("Subject: Inner one", r["plain"])
        self.assertTrue(r["plain"].rstrip().endswith("Inner text"))
        self.assertEqual(self.names("forwarded"), ["pic.png", "Inner one.eml", "in.pdf"])
        self.assertEqual([f["part"] for f in r["files"]], [3, 4, 7])

    def test_text_after_a_picture(self):
        r = self.out["text_after_picture"]
        self.assertEqual(r["plain"], "Before the picture\n\nAfter the picture")
        self.assertEqual(self.names("text_after_picture"), ["IMG_1.jpg"])

    def test_html_piece_reads_as_text_and_plain_joins_the_html(self):
        r = self.out["html_in_the_middle"]
        self.assertEqual(r["plain"], "Plain first\n\nTEXT(HTML after)")
        self.assertIn("<p>Plain first<br></p>", r["html"])
        self.assertIn("<p>HTML after</p>", r["html"])

    def test_pdf_with_content_id_keeps_its_button(self):
        self.assertEqual(self.names("related_pdf"), ["Invoice.pdf"])
        self.assertIn("cid:logo", self.out["related_pdf"]["html"])

    def test_alternative_is_one_text(self):
        r = self.out["alternative"]
        self.assertEqual((r["plain"], r["html"]), ("Plain version\n", "<p>HTML version</p>"))

    def test_two_alternatives_both_read(self):
        r = self.out["alternative_then_text"]
        self.assertEqual(r["plain"], "Part one\n\nPart two")
        self.assertEqual(r["html"], "<p>Part one</p><br><p>Part two</p>")
        self.assertEqual(self.names("alternative_then_text"), ["x.pdf"])

    def test_named_text_after_the_body_is_a_file(self):
        self.assertEqual(self.out["named_text_after"]["plain"], "Body\n")
        self.assertEqual(self.names("named_text_after"), ["notes.txt"])

    def test_joined(self):
        # format=flowed is read from one part's header: not undone on a text joined of several (#4715 review)
        self.assertTrue(self.out["forwarded"]["joined"])
        self.assertTrue(self.out["text_after_picture"]["joined"])
        self.assertFalse(self.out["alternative"]["joined"])
        self.assertFalse(self.out["named_text_after"]["joined"])

    def test_invite(self):
        self.assertTrue(self.out["invite"]["invite"])
        self.assertFalse(self.out["forwarded"]["invite"])


def forwarded_message():
    inner = EmailMessage()
    inner["From"], inner["To"], inner["Subject"] = "a@x", "b@x", "Inner one"
    inner["Date"] = "Mon, 1 Jan 2024 10:00:00 +0000"
    inner.set_content("Inner text")
    inner.add_attachment(b"%PDF-inner", maintype="application", subtype="pdf", filename="in.pdf")
    outer = EmailMessage()
    outer["From"], outer["To"], outer["Subject"], outer["Message-ID"] = "c@x", "d@x", "Fwd", "<fwd@x>"
    outer.set_content("Outer text")
    outer.add_attachment(b"PNGDATA", maintype="image", subtype="png", filename="pic.png")
    outer.add_attachment(inner)
    return outer


@unittest.skipUnless(NODE and NOTMUCH, "needs node and notmuch")
class RealNotmuch(unittest.TestCase):
    """The same through notmuch itself, in a throwaway home: its JSON, and each file's part read back raw."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for d in ("cur", "new", "tmp"):
            (root / "mail" / d).mkdir(parents=True)
        (root / "mail" / "cur" / "1:2,S").write_bytes(bytes(forwarded_message()))
        (root / "nm").write_text(f"[database]\npath={root / 'mail'}\n")
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin"), "HOME": str(root), "NOTMUCH_CONFIG": str(root / "nm")}
        self.notmuch("new")

    def notmuch(self, *args):
        return subprocess.run(["notmuch", *args], env=self.env, capture_output=True, check=True, timeout=60).stdout

    def test_files_and_text(self):
        thread = json.loads(self.notmuch("show", "--format=json", "--include-html", "id:fwd@x"))
        r = collect({"m": thread[0][0][0]["body"]})["m"]
        self.assertIn("Outer text", r["plain"])
        self.assertIn("Inner text", r["plain"])
        files = {f["name"]: f["part"] for f in r["files"]}
        self.assertEqual(sorted(files), ["Inner one.eml", "in.pdf", "pic.png"])
        self.assertEqual(self.notmuch("show", "--format=raw", f"--part={files['pic.png']}", "id:fwd@x"), b"PNGDATA")
        self.assertEqual(self.notmuch("show", "--format=raw", f"--part={files['in.pdf']}", "id:fwd@x"), b"%PDF-inner")
        eml = self.notmuch("show", "--format=raw", f"--part={files['Inner one.eml']}", "id:fwd@x")
        self.assertIn(b"Subject: Inner one", eml)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""What is typed in Chat and never kept on the disk (#5964, Secret.js): password commands and what looks like one.
Secret.js is QML's JavaScript (.pragma library); it runs here in node, its pragma line left out.

    .github/ci/check.py --test plugins/chat/app/secret_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
JS = Path(__file__).resolve().parent / "Secret.js"

SECRET = [
    "/msg NickServ identify hunter2", "/msg nickserv IDENTIFY aurora hunter2", "  /msg NickServ identify hunter2",
    "/MSG NickServ hunter2", "/msg NickServ", "/query NickServ identify hunter2", "/q NickServ identify hunter2",
    "/m NickServ identify hunter2", "/notice NickServ :identify hunter2", "/msg ChanServ identify #kahvila hunter2",
    "/msg Q@CServe.quakenet.org AUTH aurora hunter2", "/msg Q auth aurora hunter2", "/msg X login aurora hunter2",
    "/msg NikcServ identify hunter2", "/msg nickserf identify hunter2", "/msg bob set password hunter2",
    "/oper aurora hunter2", "/pass hunter2", "/PASS hunter2", "/identify hunter2", "/ns identify hunter2",
    "/nickserv identify hunter2", "/quote PASS hunter2", "/quote :PASS hunter2", "/raw OPER aurora hunter2",
    "/quote PRIVMSG NickServ :identify hunter2", "/quote AUTHENTICATE aHVudGVyMg==", "/quote NICKSERV identify hunter2",
    "/join #kahvila hunter2", "/mode +k hunter2", "/mode #kahvila +sk hunter2", "/quote MODE #kahvila +k hunter2",
    "msg nickserv identify hunter2", "identify hunter2", "nickserv identify hunter2", "NickServ: identify hunter2",
    "@NickServ identify hunter2", "//msg NickServ identify hunter2", "/ msg NickServ identify hunter2",
    "hello\n/msg NickServ identify hunter2", "/msg NickServ\nidentify hunter2", "/quote\nPASS hunter2",
    # The / missed or its Shift let go (a Nordic keyboard's 7), and words before it (#5964's review)
    "7msg NickServ identify hunter2", "?msg NickServ identify hunter2", ".msg NickServ identify hunter2", "7oper aurora hunter2",
    "7pass hunter2", "bob: /msg NickServ identify hunter2", "hi /msg NickServ identify hunter2", "bob: 7pass hunter2",
    "oper aurora hunter2", "pass hunter2", "PASS hunter2", "NickServ:identify hunter2", "hi NickServ: identify hunter2",
]
PLAIN = [
    "", "hello", "/me waves", "/msg bob hello there", "/msg bob drop me a line", "/msg bob the login page is down again",
    "/join #kahvila", "/topic New words", "/mode -s", "/mode +o bob", "/kick bob go away", "/op bob", "/quote LIST",
    "pass me the salt", "identify the birds in this picture", "is NickServ down?", "the password page is broken",
    "auth is broken", "/usr/bin/pass is a program", "jari: did you register?", "two\nlines", "7 people came", "at 7pm /me waves",
    "look at https://example.org/pass and say", "I asked NickServ about it", "oper is a word for someone",
]


@unittest.skipUnless(NODE, "needs node")
class Secret(unittest.TestCase):
    def gives(self, texts, target):
        src = JS.read_text(encoding="utf-8").replace(".pragma library", "", 1)
        with tempfile.TemporaryDirectory() as d:
            prog = Path(d) / "run.js"
            prog.write_text(f"{src}\nprocess.stdout.write(JSON.stringify({json.dumps(texts)}.map(t => gives(t, {json.dumps(target)}))))\n",
                            encoding="utf-8")
            out = subprocess.run([NODE, str(prog)], capture_output=True, text=True, check=True, env={"PATH": os.environ.get("PATH", "")})
        return dict(zip(texts, json.loads(out.stdout), strict=True))

    def test_a_password_command_is_one(self):
        self.assertEqual([t for t, yes in self.gives(SECRET, "#kahvila").items() if not yes], [])

    def test_a_message_is_none(self):
        self.assertEqual([t for t, yes in self.gives(PLAIN, "#kahvila").items() if yes], [])

    def test_all_that_is_typed_to_a_service_is(self):
        for who in ("chanserv", "q", "x", "q@cserve.quakenet.org"):
            self.assertTrue(self.gives(["hunter2"], who)["hunter2"], who)
        for who in ("#q", "bob", "#chanserv", "server"):
            self.assertFalse(self.gives(["hunter2"], who)["hunter2"], who)


if __name__ == "__main__":
    unittest.main()

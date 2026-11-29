"""signals_recent without the mail Access › Mail keeps from Claude (blocked_mail.py, #3756): python3 blocked_mail_test.py.
A stand-in for `nightmail blocked-signals` says which are blocked; what can't be told hides every mail signal."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blocked_mail  # noqa: E402

SIGNALS = [{"t": "wake", "data": {}},
           {"t": "mail.new", "data": {"id": "a@bank.fi", "from": "a@bank.fi"}},
           {"t": "mail.new", "data": {"id": "b@b.c", "from": "b@b.c"}},
           {"t": "mail.sync.failed", "data": {"account": "all", "error": "x"}}]

FAKE = """#!/bin/sh
[ "$1" = blocked-signals ] && [ "$NIGHTDRIVE_MCP" = 1 ] || exit 2
cat > "$(dirname "$0")/stdin"; printf '%s' "$NIGHTDRIVE_MCP_OPTIONS" > "$(dirname "$0")/options"
echo "$ANSWER"
"""


class Keep(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = os.path.join(self.dir, "nightmail")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        os.chmod(self.fake, 0o755)

    def keep(self, options_from, answer="[true, false, false]"):
        env = {"ANSWER": answer}
        if options_from is not None:
            env["NIGHTDRIVE_MCP_OPTIONS_FROM"] = options_from
        with mock.patch.object(blocked_mail, "NIGHTMAIL", self.fake), mock.patch.dict(os.environ, env):
            if options_from is None:
                os.environ.pop("NIGHTDRIVE_MCP_OPTIONS_FROM", None)
            return [s["t"] + ":" + s["data"].get("id", "") for s in blocked_mail.keep(SIGNALS)]

    def test_mail_says_which(self):
        got = self.keep(json.dumps({"mail": {"blocked": ["bank.fi"]}}))
        self.assertEqual(got, ["wake:", "mail.new:b@b.c", "mail.sync.failed:"])
        with open(os.path.join(self.dir, "options")) as f:
            self.assertEqual(json.load(f), {"blocked": ["bank.fi"]})
        with open(os.path.join(self.dir, "stdin")) as f:
            self.assertEqual(len(json.load(f)), 3)      # only Mail's signals go to it

    def test_nothing_blocked_asks_nothing(self):
        self.assertEqual(len(self.keep(json.dumps({"mail": {"blocked": []}}))), 4)
        self.assertEqual(len(self.keep(None)), 4)       # a terminal's --for-claude: no list
        self.assertFalse(os.path.exists(os.path.join(self.dir, "stdin")))

    def test_what_cant_be_told_hides(self):
        self.assertEqual(self.keep("not json"), ["wake:"])
        self.assertEqual(self.keep(json.dumps({"mail": {"blocked": ["x.y"]}}), answer="[true]"), ["wake:"])
        self.assertEqual(self.keep(json.dumps({"mail": {"blocked": ["x.y"]}}), answer="oops"), ["wake:"])


if __name__ == "__main__":
    unittest.main()

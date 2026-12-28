"""Words on their way into a session (web/pending.js, pendingview.js, #6090): why they didn't get there is shown, Send
again keeps the message's id when nobody knows whether it went, and words Claude Code was seen to take never offer it.

    .github/ci/check.py --test config/companion/lib/pending_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
STUBS = {
    "api.js": """let n = 0; export const uuid = () => `id-${++n}`; export const get = async () => []; export const subscribe = () => {};
export const esc = s => String(s).replace(/</g, "&lt;");""",
    "icons.js": "export const icon = n => `<i>${n}</i>`;",
    "msgpics.js": "export const messageHTML = t => t;",
    "taskrefs.js": "export const isRun = () => false;",
    "threadline.js": "export const taskWords = t => t, yourWords = t => t;",
    "package.json": '{"type": "module"}',
}
PROG = r"""
const dir = process.argv[1], out = {};
const p = await import(dir + "/pending.js"), v = await import(dir + "/pendingview.js");
const now = Date.now;
const later = () => { Date.now = () => now() + 60000; };
const html = id => v.pendingHTML(id).replace(/\s+/g, " ");
const ids = [];
const say = (s, text, answer) => p.track(s, text, async id => { ids.push(id); return answer; });
// a request that failed: why, and the same id again
out.failed = await say("a", "hello", { ok: false, error: "Its input line has a <draft>" });
out.why = html("a");
await say("a", "hello", { ok: false, error: "No connection to the computer" });
out.one = p.pending("a").length;
out.went = await say("a", "hello", { ok: true, how: "typed" });
out.waiting = html("a");
later();
p.reconcile("a", []);
out.late = html("a");
await say("a", "hello", { ok: true, how: "typed" });          // it did go: sending it again is another message
await say("a", "other", { ok: true, how: "typed" });
out.ids = ids;
// the computer can't tell whether it went
const n = ids.length;
await say("c", "maybe", { ok: false, error: "It may have gone already", final: true });
out.final = html("c");
await say("c", "maybe", { ok: true, how: "taken" });
out.anew = ids[n] !== ids[n + 1];
// taken, not in the log
Date.now = now;
await say("b", "/clear", { ok: true, how: "taken" });
later();
p.reconcile("b", []);
out.taken = html("b");
p.reconcile("b", [{ role: "user", kind: "text", text: "/clear" }]);
out.gone = html("b");
await say("d", "a\u0308a\u0308ni", { ok: true, how: "taken" });
p.reconcile("d", [{ role: "user", kind: "text", text: "\u00e4\u00e4ni" }]);
out.composed = html("d");
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node")
class Pending(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for name in ("pending.js", "pendingview.js"):
                shutil.copy(os.path.join(WEB, name), d)
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d], capture_output=True, text=True, timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_why_is_shown(self):
        self.assertIs(self.got["failed"], False)
        self.assertIn("Its input line has a &lt;draft>", self.got["why"])
        self.assertIn("data-resend", self.got["why"])

    def test_faded_until_the_log_has_it(self):
        self.assertIs(self.got["went"], True)
        self.assertIn("sending", self.got["waiting"])
        self.assertIn("the session doesn't have it", self.got["late"])

    def test_send_again_keeps_the_id_until_it_went(self):
        a, b, c, d, e = self.got["ids"][:5]
        self.assertTrue(a == b == c)
        self.assertEqual(len({c, d, e}), 3)
        self.assertEqual(self.got["one"], 1)

    def test_no_send_again_when_it_cant_tell(self):
        self.assertIn("may have gone", self.got["final"])
        self.assertNotIn("data-resend", self.got["final"])
        self.assertTrue(self.got["anew"])       # sent from the field, after a look at the computer

    def test_taken_words_offer_no_second_time(self):
        self.assertIn("Claude Code took it", self.got["taken"])
        self.assertNotIn("data-resend", self.got["taken"])
        self.assertNotIn("Didn't get there", self.got["taken"])
        self.assertEqual((self.got["gone"], self.got["composed"]), ("", ""))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Claude's clipboard_copy (#5543): the text goes on the clipboard, and its undo puts back what was there before (an
image as an image), clears instead of bringing a password manager's copy back, and leaves alone what the user copied
since. wl-copy and wl-paste are stubs over a folder: the real clipboard isn't touched."""
import json, os, shutil, stat, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "clipboard")

# The clipboard is $CLIP/types (one per line) and $CLIP/data; wl-copy offers its type and the text aliases
STUBS = {
    "wl-copy": r'''
if [[ $1 == --clear ]]; then rm -f "$CLIP/types" "$CLIP/data"; exit 0; fi
[[ $1 == --type ]] && t=$2
cat > "$CLIP/data"
# As the real one: a child stays behind to serve the clipboard, holding stderr (the call mustn't wait for it)
( exec </dev/null >/dev/null; sleep 8 ) &
if [[ $t == text/* ]]; then printf '%s\n' "$t" text/plain UTF8_STRING > "$CLIP/types"; else echo "$t" > "$CLIP/types"; fi
''',
    "wl-paste": r'''
[[ -f $CLIP/types ]] || { echo "Nothing is copied" >&2; exit 1; }
if [[ $1 == --list-types ]]; then cat "$CLIP/types"; exit 0; fi
cat "$CLIP/data"
''',
}


class Clipboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="clip")
        bin_dir = os.path.join(self.tmp, "bin")
        self.clip = os.path.join(self.tmp, "clip")
        os.makedirs(bin_dir)
        os.makedirs(self.clip)
        os.makedirs(os.path.join(self.tmp, "run"))
        for name, body in STUBS.items():
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.env = {"PATH": bin_dir + ":" + os.environ["PATH"], "CLIP": self.clip, "HOME": self.tmp,
                    "XDG_RUNTIME_DIR": os.path.join(self.tmp, "run")}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, data, *types):
        with open(os.path.join(self.clip, "types"), "w") as f:
            f.write("\n".join(types) + "\n")
        with open(os.path.join(self.clip, "data"), "wb") as f:
            f.write(data)

    def now(self):
        try:
            with open(os.path.join(self.clip, "types")) as t, open(os.path.join(self.clip, "data"), "rb") as d:
                return t.read().split("\n")[0], d.read()
        except FileNotFoundError:
            return None

    def run_(self, *args, text=None):
        return subprocess.run([SCRIPT, *args], input=text, env=self.env, capture_output=True, timeout=10)

    def copy(self, text):
        p = self.run_("copy", "--json", text=text.encode())
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_copy_then_undo_puts_back_the_text(self):
        self.put(b"before", "text/plain;charset=utf-8", "text/plain")
        out = self.copy("https://example.org/a b")
        self.assertEqual(self.now()[1], b"https://example.org/a b")
        self.assertEqual(out["copied"], 23)
        self.assertEqual(out["what"], "“https://example.org/a b”")
        self.assertRegex(out["previous"], r"^[0-9a-f]{16}$")
        p = self.run_("restore", out["previous"], "--if", out["sha"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.now(), ("text/plain;charset=utf-8", b"before"))

    def test_an_image_comes_back_as_an_image(self):
        self.put(b"\x89PNG...", "image/png", "text/html")
        out = self.copy("x")
        self.run_("restore", out["previous"], "--if", out["sha"])
        self.assertEqual(self.now(), ("image/png", b"\x89PNG..."))

    def test_a_password_is_never_kept_and_undo_clears(self):
        self.put(b"hunter2", "text/plain", "x-kde-passwordManagerHint")
        out = self.copy("x")
        self.assertEqual(out["previous"], "secret")
        kept = os.path.join(self.tmp, "run/nightdrive/clipboard")
        self.assertFalse(os.path.isdir(kept) and os.listdir(kept))
        p = self.run_("restore", "secret", "--if", out["sha"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIsNone(self.now())

    def test_an_empty_clipboard_undoes_to_empty(self):
        out = self.copy("x")
        self.assertEqual(out["previous"], "none")
        self.run_("restore", "none", "--if", out["sha"])
        self.assertIsNone(self.now())

    def test_undo_leaves_what_the_user_copied_since(self):
        self.put(b"before", "text/plain")
        out = self.copy("x")
        self.put(b"mine", "text/plain")
        p = self.run_("restore", out["previous"], "--if", out["sha"])
        self.assertEqual(p.returncode, 1)
        self.assertIn(b"copied since", p.stderr)
        self.assertEqual(self.now()[1], b"mine")

    def test_a_key_that_isnt_one_never_reads_a_path(self):
        out = self.copy("x")
        p = self.run_("restore", "../../etc", "--if", out["sha"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIsNone(self.now())

    def test_long_text_is_cut_in_the_notice(self):
        out = self.copy("word " * 30)
        self.assertEqual(len(out["what"]), 42)
        self.assertTrue(out["what"].endswith("…”"))

    def test_no_text_copies_nothing(self):
        self.put(b"before", "text/plain")
        p = self.run_("copy", "--json", text=b"")
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.now()[1], b"before")


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""`files pick` (pick.py): where its window opens for START and what it asks for, and the whole round with a stand-in
`qs` on PATH that plays the picker, so no window opens: the paths out on stdout (and only they: the picker's own log
goes to stderr), a cancel as exit 1, and a picker that dies without an answer as exit 2."""
import json, os, shutil, subprocess, sys, tempfile, textwrap, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import pick
    HAVE_GI = True
except (ImportError, ValueError):
    HAVE_GI = False

# The stand-in picker: logs to stdout as Quickshell does, then answers as the request's title says
FAKE_QS = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys
    print("INFO: Launching config", flush=True)
    d = os.environ["FILES_PICK"]
    req = json.load(open(os.path.join(d, "request.json")))
    open(os.path.join(d, "ready"), "w").write("1")
    if req["title"] == "die":
        sys.exit(1)
    answer = {"cancel": True} if req["title"] == "cancel" else {"paths": [req["select"] or req["folder"]], "req": req}
    json.dump(answer, open(os.path.join(d, "answer.json"), "w"))
""")


@unittest.skipUnless(HAVE_GI, "needs python3-gobject")
class Start(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "proj"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_folder_is_picked_in_its_parent(self):
        p = os.path.join(self.tmp, "proj")
        self.assertEqual(pick.start_of(p), (self.tmp, p))

    def test_slash_opens_inside(self):
        p = os.path.join(self.tmp, "proj")
        self.assertEqual(pick.start_of(p + "/"), (p, ""))

    def test_missing_opens_nearest_folder(self):
        self.assertEqual(pick.start_of(os.path.join(self.tmp, "gone", "deeper")), (self.tmp, ""))

    def test_none(self):
        self.assertEqual(pick.start_of(""), ("", ""))

    def test_folder_request(self):
        args = type("A", (), dict(start="", title="", accept="", folder=True, multiple=False))
        req = pick.request_of(args)
        self.assertEqual((req["mode"], req["directory"], req["accept"]), ("open", True, "Choose"))


@unittest.skipUnless(HAVE_GI, "needs python3-gobject")
class Round(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "bin").mkdir()
        (self.tmp / "proj").mkdir()
        qs = self.tmp / "bin" / "qs"
        qs.write_text(FAKE_QS)
        qs.chmod(0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_pick(self, *args):
        env = dict(os.environ, PATH=f"{self.tmp / 'bin'}:{os.environ.get('PATH', '/usr/bin')}",
                   XDG_RUNTIME_DIR=str(self.tmp), FILES_PICK_READY_S="5")
        env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)       # nothing to place: no hyprctl calls on the user's desktop
        return subprocess.run([sys.executable, "-I", str(HERE / "pick.py"), *args], env=env,
                              capture_output=True, text=True, timeout=20)

    def test_picked(self):
        r = self.run_pick("--folder", str(self.tmp / "proj"))
        self.assertEqual((r.returncode, r.stdout), (0, f"{self.tmp / 'proj'}\n"))
        self.assertIn("Launching", r.stderr)

    def test_json(self):
        r = self.run_pick("--folder", "--json", str(self.tmp / "proj") + "/")
        self.assertEqual(json.loads(r.stdout), {"paths": [str(self.tmp / "proj")]})

    def test_cancel(self):
        r = self.run_pick("--folder", "--title", "cancel")
        self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_failed(self):
        r = self.run_pick("--folder", "--title", "die")
        self.assertEqual((r.returncode, r.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()

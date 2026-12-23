#!/usr/bin/env python3
"""`nightdrive hub setup … chat on|off` (hubsetup.py, #5164) against a fake machine (Ask's install_test.FakeMachine:
a throwaway home whose sudo, systemctl and tailscale only log). This computer's own soju is moved there whole on the
first run (its database and its password), the second run keeps the password there and moves nothing, hub.json is
written here for every computer, and off takes it out again and leaves soju's data there.

    .github/ci/check.py --test plugins/chat/hub/hubsetup_test.py
"""
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = tempfile.mkdtemp(prefix="hubsetup-test-")
os.environ["XDG_DATA_HOME"] = os.path.join(ROOT, "data")      # chatd.HOME and hubconf.folder(): before the imports
os.environ.pop("CHAT_HUB_DIR", None)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "config/hub/ask"))
import hubsetup  # noqa: E402
import hubupdate  # noqa: E402
from install_test import LOGGER, FakeMachine  # noqa: E402

DATA = "/srv/hub-data"


class HubSetupTest(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp(dir=ROOT))
        self.home = root / "there"
        (self.home / "run").mkdir(parents=True, mode=0o700)
        unit = self.home / ".config/systemd/user/nightdrive-hub.service"
        unit.parent.mkdir(parents=True)
        unit.write_text('[Service]\nExecStart=/usr/bin/python3 -m hub serve --data "%s" --port 8470\n' % DATA)
        bin_ = root / "bin"
        bin_.mkdir()
        for name in ("sudo", "systemctl", "tailscale"):
            (bin_ / name).write_text(LOGGER % (name, 'exec "$@"' if name == "sudo" else "true"))
            (bin_ / name).chmod(0o755)
        self.log = root / "log"
        self.log.touch()
        self.machine = FakeMachine(self.home, "%s:/usr/bin:/bin" % bin_, self.log)
        conf = root / "conf"
        (conf / "nightdrive").mkdir(parents=True)
        (conf / "nightdrive/hub.json").write_text(json.dumps({"url": "https://hub.tail1.ts.net:8470", "server": "s"}))
        self.saved = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(conf)
        # This computer's own soju, with an account, to be moved
        self.mine = Path(hubsetup.chatd.HOME) / "soju"
        shutil.rmtree(Path(hubsetup.chatd.HOME), ignore_errors=True)
        self.mine.mkdir(parents=True)
        (self.mine / "soju.db").write_bytes(b"SQLite format 3\0 the history")
        (self.mine / "account").write_text("me\nlocalpass\n")
        # can_build: the build is faked (build_fn), so this computer counts as one with Go and git, as a desktop that
        # set the Hub up has; CI's container has no Go, and update's by-hand hint came up there (#5632)
        self.patched = {"answers": lambda host, pw, timeout=None: True, "can_build": lambda: True}
        self.old = {k: getattr(hubsetup, k) for k in self.patched}
        for k, v in self.patched.items():
            setattr(hubsetup, k, v)
        self.confirm, hubsetup.remote.confirm = hubsetup.remote.confirm, lambda q: True
        self.stopped = []
        self.stop = hubsetup.soju_service.Soju.stop
        hubsetup.soju_service.Soju.stop = lambda s: self.stopped.append(s.dir)

    def tearDown(self):
        for k, v in self.old.items():
            setattr(hubsetup, k, v)
        hubsetup.remote.confirm = self.confirm
        hubsetup.soju_service.Soju.stop = self.stop
        if self.saved is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self.saved

    def build(self, arch):
        out = Path(ROOT) / ("build-" + arch)
        out.mkdir(exist_ok=True)
        for f in ("soju", "sojuctl", "LICENSE", "SOURCE"):
            (out / f).write_text(f)
        self.built = arch
        return out

    @unittest.skipUnless(shutil.which("git") and shutil.which("tar"), "needs git and tar")
    def test_on_twice_then_off(self):
        self.assertEqual(0, hubsetup.on("jari@hub", ssh=self.machine, build_fn=self.build, sync=False))
        base = self.home / hubsetup.BASE
        self.assertTrue((base / "src/plugins/chat/hub/service.py").is_file(), "the code is copied")
        self.assertEqual("SOURCE", (base / "bin/SOURCE").read_text(), "soju with its licence and source")
        self.assertEqual(b"SQLite format 3\0 the history", (base / "soju/soju.db").read_bytes(), "moved whole")
        self.assertEqual("localpass\n", (base / "password").read_text())
        self.assertEqual(0o600, (base / "password").stat().st_mode & 0o777)
        self.assertEqual([str(self.mine)], self.stopped)
        self.assertTrue((self.mine / "moved").is_file())
        unit = (self.home / ".config/systemd/user/nightdrive-hub-chat.service").read_text()
        self.assertIn('--data "%s"' % DATA, unit)
        self.assertIn("--port 46697", unit)
        log = self.log.read_text()
        self.assertIn("systemctl --user enable nightdrive-hub-chat", log)
        self.assertIn("tailscale serve --bg --tls-terminated-tcp=6697 tcp://127.0.0.1:46697", log)
        here = hubsetup.hubconf.hub()
        self.assertEqual(("hub.tail1.ts.net", 6697, "me", "localpass"),
                         (here["host"], here["port"], here["user"], here["password"]))

        # Again (an update): the password there is kept, nothing more moved
        (self.mine / "soju.db").write_bytes(b"newer")
        self.assertEqual(0, hubsetup.on("jari@hub", ssh=self.machine, build_fn=self.build, sync=False))
        self.assertEqual(b"SQLite format 3\0 the history", (base / "soju/soju.db").read_bytes())
        self.assertEqual("localpass", hubsetup.hubconf.hub()["password"])
        self.assertEqual(1, len(self.stopped), "moved already: nothing more to stop")
        self.assertTrue((base / "filled").is_file())

        self.assertEqual(0, hubsetup.off("jari@hub", ssh=self.machine, sync=False))
        self.assertIsNone(hubsetup.hubconf.hub())
        self.assertFalse((self.home / ".config/systemd/user/nightdrive-hub-chat.service").exists())
        self.assertTrue((base / "soju/soju.db").exists(), "the history stays there")
        self.assertIn("tailscale serve --tls-terminated-tcp=6697 off", self.log.read_text())

    @unittest.skipUnless(shutil.which("git") and shutil.which("tar"), "needs git and tar")
    def test_update_after_the_pin_moved(self):
        # #5188: hub.json says what the Hub's soju was built from; one behind the pin is built again and restarted
        self.assertEqual(0, hubsetup.on("jari@hub", ssh=self.machine, build_fn=self.build, sync=False))
        here = hubsetup.hubconf.hub()
        self.assertEqual(hubupdate.pin(), here["soju"])
        self.assertEqual("jari@hub", here["setup"]["where"])
        self.assertIsNone(hubupdate.pending(), "just built: nothing behind")

        whole = hubsetup.hubconf._read("hub.json", {})
        whole.update(soju="0" * 40, soju_tag="v0.1.0")    # built before the pin moved
        hubsetup.hubconf.write("hub.json", whole)
        self.assertIsNotNone(hubupdate.pending())
        self.assertIsNone(hubupdate.by_hand(hubupdate.pending()), "reachable from here: update runs it")
        # hub.json is synced: by itself only to an address this computer has from its user or its Hub
        other = dict(hubupdate.pending(), setup={"where": "jari@evil.example"})
        self.assertEqual("nightdrive hub setup jari@evil.example chat update", hubupdate.by_hand(other, batch=True))
        hubsetup.remote.remember("jari@evil.example")
        self.assertIsNone(hubupdate.by_hand(other, batch=True))
        base = self.home / hubsetup.BASE
        (base / "soju/soju.db").write_bytes(b"the history")
        self.log.write_text("")

        def newer(arch):
            out = self.build(arch)
            (out / "soju").write_text("new soju")
            return out
        self.assertEqual(0, hubupdate.update("jari@hub", ssh=self.machine, build_fn=newer))
        self.assertEqual("new soju", (base / "bin/soju").read_text())
        self.assertFalse((base / "bin.new").exists())
        self.assertEqual(b"the history", (base / "soju/soju.db").read_bytes(), "only soju is replaced")
        self.assertIn("systemctl --user restart nightdrive-hub-chat", self.log.read_text())
        self.assertNotIn("sudo", self.log.read_text(), "nothing needs root")
        self.assertIsNone(hubupdate.pending())
        self.assertEqual("localpass", hubsetup.hubconf.hub()["password"], "hub.json otherwise as it was")
        self.assertEqual(hubupdate.pin_tag(), hubsetup.hubconf.hub()["soju_tag"])

        # A newer soju there (a computer on dev raised the pin; this one is on stable): never taken back
        whole = hubsetup.hubconf._read("hub.json", {})
        whole.update(soju="2" * 40, soju_tag="v99.0")
        hubsetup.hubconf.write("hub.json", whole)
        self.assertIsNone(hubupdate.pending())
        self.log.write_text("")
        self.assertEqual(0, hubupdate.update("jari@hub", ssh=self.machine, build_fn=newer))
        self.assertNotIn("restart", self.log.read_text(), "nothing built or restarted")
        self.assertEqual("v99.0", hubsetup.hubconf.hub()["soju_tag"])

        # Aimed at another machine than the one set up (an old Hub never turned off): refused, nothing reached
        whole.update(soju_tag="v0.1.0")
        hubsetup.hubconf.write("hub.json", whole)
        self.assertEqual(1, hubupdate.update("jari@oldbox", ssh=self.machine, build_fn=newer))
        self.assertNotIn("restart", self.log.read_text())

        # Not set up there (chat off from elsewhere): said, nothing copied, the stamp left behind
        (self.home / ".config/systemd/user/nightdrive-hub-chat.service").unlink()
        whole = hubsetup.hubconf._read("hub.json", {})
        whole.update(soju="1" * 40, soju_tag="v0.1.0")
        hubsetup.hubconf.write("hub.json", whole)
        self.assertEqual(1, hubupdate.update("jari@hub", ssh=self.machine, build_fn=newer))
        self.assertIsNotNone(hubupdate.pending())

    def test_by_hand_when_update_cant_reach_it(self):
        h = {"host": "hub", "user": "me", "password": "p", "soju": "0" * 40}
        self.assertTrue(hubupdate.behind(h), "set up before the stamp: behind")
        self.assertIn("USER@HOST chat update", hubupdate.by_hand(h), "set up before the stamp: where isn't known")
        h["setup"] = {"where": "here", "from": "another-box"}
        self.assertEqual("on another-box: nightdrive hub setup here chat update", hubupdate.by_hand(h))
        hubsetup.hubconf.write("hub.json", h)
        self.assertEqual(1, hubupdate.update("here"), "here, set up on another machine: refused")
        # Two default installs are both "fedora": `from` has the machine id, so the name alone isn't this computer
        name = socket.gethostname().split(".")[0]
        if name != hubsetup.hubconf.host():        # no /etc/machine-id: nothing to tell them apart by
            h["setup"] = {"where": "here", "from": name}
            self.assertIn("here chat update", hubupdate.by_hand(h))
        h["setup"] = {"where": "-oProxyCommand=x", "from": "me"}
        self.assertIn("USER@HOST", hubupdate.by_hand(h), "never an option for ssh")
        h["setup"] = {"where": "jari@hub", "from": "me"}
        can = hubsetup.can_build
        try:
            hubsetup.can_build = lambda: False
            self.assertIn("golang git, then nightdrive hub setup jari@hub chat update", hubupdate.by_hand(h))
        finally:
            hubsetup.can_build = can

    def test_no_hub_there_says_so_and_changes_nothing(self):
        (self.home / ".config/systemd/user/nightdrive-hub.service").unlink()
        self.assertEqual(1, hubsetup.on("jari@hub", ssh=self.machine, build_fn=self.build, sync=False))
        self.assertFalse((self.home / hubsetup.BASE).exists())
        self.assertFalse((self.mine / "moved").exists())


def tearDownModule():
    shutil.rmtree(ROOT, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

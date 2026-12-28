#!/usr/bin/env python3
"""Deck's start waits for the network (#5104): at login `deck-window` ran a second before the Wi-Fi was up, and the
player, which signs in only as it starts, ended with a name lookup error. Stand-ins for getent, deck and notify-send
answer, in a throwaway home."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

WINDOW = Path(__file__).resolve().parent.parent / "bin" / "deck-window"

# `deck serve`: needs the network as it starts, as the real one does; then holds the lock and has its state file
DECK = """#!/bin/bash
echo "$1" >> "$HOME/deck-calls"
[[ $1 == serve ]] || exit 0
[[ -e $HOME/online ]] || { echo "deck: could not connect to Spotify: failed to lookup address information" >&2; exit 1; }
[[ -e $HOME/signin ]] && exec python3 -I "$HOME/signin.py"
[[ -e $HOME/broken ]] && { echo "deck: Bad credentials" >&2; exit 1; }
mkdir -p "$XDG_RUNTIME_DIR/deck"
exec 9>"$XDG_RUNTIME_DIR/deck/deck.lock"; flock -n 9 || exit 1
echo "{\\"pid\\": $$}" > "$XDG_RUNTIME_DIR/deck/state.json"
exec sleep 20
"""
# The first sign-in: Deck holds its lock, prints the address and listens for the browser, with no state file yet
SIGNIN = """import fcntl, os, socket, time
run = os.environ["XDG_RUNTIME_DIR"] + "/deck"
os.makedirs(run, exist_ok=True)
lock = open(run + "/deck.lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX)
s = socket.create_server(("127.0.0.1", 0))
open(os.environ["HOME"] + "/signin-pid", "w").write(str(os.getpid()))
print("Sign in to Spotify in the browser that opens…")
print("Browse to: https://accounts.spotify.com/authorize?client_id=x&redirect_uri=http%3A%2F%2F127.0.0.1%3A"
      + str(s.getsockname()[1]) + "%2Flogin&scope=streaming", flush=True)
home = os.environ["HOME"]
while not os.path.exists(home + "/signed-in"):
    time.sleep(0.1)
s.close()                     # the browser came back: Deck connects, with no state file yet
while not os.path.exists(home + "/connected"):
    if os.path.exists(home + "/refused"):
        raise SystemExit("deck: Spotify sign-in failed")
    time.sleep(0.1)
open(run + "/state.json", "w").write('{"pid": %d}' % os.getpid())
time.sleep(20)
"""
XDG_OPEN = '#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/opened"\n'
GETENT = '#!/bin/sh\n[ -e "$HOME/online" ]\n'
NOTIFY = '#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/notified"\n'


@unittest.skipUnless(shutil.which("jq") and shutil.which("flock"), "needs jq and flock")
class Start(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        bin_ = self.home / ".local/bin"
        bin_.mkdir(parents=True)
        # The plugin's copy has no deck_signals.py (it would outlive the test) and shorter waits
        plugin = self.home / "deck-plugin"
        (plugin / "bin").mkdir(parents=True)
        (plugin / "app").mkdir()
        (plugin / "app/kit").symlink_to(WINDOW.parent.parent / "app/kit", target_is_directory=True)
        text = WINDOW.read_text()
        for old, new in (("NET_WAIT=10 ", "NET_WAIT=1 "), ("NET_WAIT_LOGIN=300 ", "NET_WAIT_LOGIN=4 "),
                         ("START_WAIT=50 ", "START_WAIT=5 ")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.window = plugin / "bin/deck-window"
        self.window.write_text(text)
        for path, script in ((self.window, None), (bin_ / "deck", DECK), (bin_ / "getent", GETENT),
                             (bin_ / "notify-send", NOTIFY), (bin_ / "xdg-open", XDG_OPEN)):
            if script:
                path.write_text(script)
            path.chmod(0o755)
        (self.home / "signin.py").write_text(SIGNIN)
        run = self.home / "run"
        run.mkdir()
        self.env = {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(run), "PATH": f"{bin_}:{os.environ['PATH']}"}
        self.addCleanup(self.end_player)

    def end_player(self):
        try:
            pid = int(self.read("run/deck/state.json").split(":")[1].strip(" }\n"))
            os.kill(pid, 15)
        except (IndexError, ValueError, ProcessLookupError):
            pass

    def read(self, name):
        f = self.home / name
        return f.read_text() if f.exists() else ""

    def start(self, command="player", **env):
        return subprocess.Popen([str(self.window), command], env={**self.env, **env})

    def test_online_starts_at_once(self):
        (self.home / "online").touch()
        self.assertEqual(self.start().wait(10), 0)
        self.assertEqual(self.read("deck-calls"), "serve\n")
        self.assertEqual(self.read("notified"), "")

    def test_login_waits_for_the_network(self):
        p = self.start("open", LAUNCH_HIDDEN="1")
        time.sleep(1.5)
        self.assertEqual(self.read("deck-calls"), "")      # not started into a missing network
        (self.home / "online").touch()
        self.assertEqual(p.wait(10), 0)
        self.assertEqual(self.read("deck-calls"), "serve\n")
        self.assertEqual(self.read("notified"), "")

    def test_login_offline_stays_quiet(self):
        self.assertEqual(self.start("open", LAUNCH_HIDDEN="1").wait(15), 1)
        self.assertEqual(self.read("notified"), "")

    def test_user_offline_is_told_in_plain_words(self):
        self.assertEqual(self.start().wait(15), 1)
        self.assertIn("no network connection", self.read("notified"))
        self.assertNotIn("lookup", self.read("notified"))

    def ask(self, command):
        return subprocess.run([str(self.window), command], env=self.env, capture_output=True, text=True, timeout=10)

    def end_signin(self):
        pid = self.read("signin-pid")
        if pid:
            try:
                os.kill(int(pid), 9)
            except ProcessLookupError:
                pass

    def test_signin_is_told_and_opened_again(self):
        (self.home / "online").touch()
        (self.home / "signin").touch()
        self.addCleanup(self.end_signin)
        # Every start used to wait START_WAIT out for a player that waited for the user (#6189)
        self.window.write_text(self.window.read_text().replace("START_WAIT=5 ", "START_WAIT=500 "))
        self.assertEqual(self.start().wait(10), 0)
        self.assertEqual(self.start().wait(5), 0)
        self.assertEqual(self.read("deck-calls"), "serve\n")
        self.assertEqual(self.ask("waits").stdout, "signin\n")
        self.assertEqual(self.ask("signin").returncode, 0)
        for _ in range(50):
            if self.read("opened"):
                break
            time.sleep(0.1)
        self.assertRegex(self.read("opened"), r"^https://accounts\.spotify\.com/authorize\?.*scope=streaming\n$")
        # Its address stays the log's last line once it has ended, and is then no sign-in to wait for
        self.end_signin()
        time.sleep(0.3)
        self.assertEqual(self.ask("waits").stdout, "")
        self.assertEqual(self.ask("signin").returncode, 1)

    def signed_in(self):
        for name in ("online", "signin"):
            (self.home / name).touch()
        self.addCleanup(self.end_signin)
        self.assertEqual(self.start().wait(10), 0)
        (self.home / "signed-in").touch()
        time.sleep(0.5)
        self.assertEqual(self.ask("waits").stdout, "starting\n")       # connecting: not "Deck isn't running"

    def test_after_the_signin_it_starts(self):
        self.signed_in()
        (self.home / "connected").touch()
        time.sleep(1.5)
        self.assertEqual(self.read("notified"), "")

    def test_a_refused_signin_is_told(self):
        self.signed_in()
        (self.home / "refused").touch()
        time.sleep(2)
        self.assertEqual(self.ask("waits").stdout, "")
        self.assertIn("sign-in failed", self.read("notified"))

    def test_two_who_ask_dont_see_each_other(self):
        lock = self.home / "run/deck/start.lock"
        lock.parent.mkdir()
        lock.touch()
        asked = [subprocess.Popen([str(self.window), "waits"], env=self.env, stdout=subprocess.PIPE) for _ in range(20)]
        self.assertEqual({p.communicate(timeout=10)[0] for p in asked}, {b""})

    def test_starting_only_while_it_starts(self):
        p = self.start()            # offline: waits for the network first
        time.sleep(0.5)
        self.assertEqual(self.ask("waits").stdout, "starting\n")
        (self.home / "online").touch()
        self.assertEqual(p.wait(10), 0)
        # Nothing the start left running holds its lock
        lock = self.home / "run/deck/start.lock"
        self.assertEqual(subprocess.run(["flock", "-n", str(lock), "true"]).returncode, 0)

    def test_another_failure_keeps_decks_own_words(self):
        (self.home / "online").touch()
        (self.home / "broken").touch()
        self.assertEqual(self.start("open", LAUNCH_HIDDEN="1").wait(15), 1)
        self.assertIn("Bad credentials", self.read("notified"))


if __name__ == "__main__":
    unittest.main()

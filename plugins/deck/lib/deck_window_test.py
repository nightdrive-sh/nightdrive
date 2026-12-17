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
[[ -e $HOME/broken ]] && { echo "deck: Bad credentials" >&2; exit 1; }
mkdir -p "$XDG_RUNTIME_DIR/deck"
exec 9>"$XDG_RUNTIME_DIR/deck/deck.lock"; flock -n 9 || exit 1
echo "{\\"pid\\": $$}" > "$XDG_RUNTIME_DIR/deck/state.json"
exec sleep 20
"""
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
                             (bin_ / "notify-send", NOTIFY)):
            if script:
                path.write_text(script)
            path.chmod(0o755)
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

    def test_another_failure_keeps_decks_own_words(self):
        (self.home / "online").touch()
        (self.home / "broken").touch()
        self.assertEqual(self.start("open", LAUNCH_HIDDEN="1").wait(15), 1)
        self.assertIn("Bad credentials", self.read("notified"))


if __name__ == "__main__":
    unittest.main()

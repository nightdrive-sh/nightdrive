#!/usr/bin/env python3
"""game-mode (#4589): `.github/ci/check.py --test config/hypr/scripts/game_mode_test.py`. While playing turns it on as
a game starts and off as it ends, back to the profile from before; a profile the user picked meanwhile stays; Always
and Off as before. A copy of the script in a throwaway home, with a stand-in busctl (the profile is a file) and
signals (the game that runs, what was asked, a rule's no)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "signals"))
from testbus import CLI, Bus  # noqa: E402

BUSCTL = '''#!/bin/bash
[[ -e $HOME/broken ]] && exit 1
case "$*" in
  *get-property*ActiveProfile) echo "s \\"$(<"$HOME/profile")\\"" ;;
  *get-property*Profiles) echo '"power-saver" "balanced" "performance"' ;;
  *set-property*) echo "${@: -1}" > "$HOME/profile" ;;
esac
'''
# ~/game: yes or no (not there: the bus doesn't answer); ~/cancel: a rule's no; ~/after: what the game is once asked
SIGNALS = '''#!/bin/bash
case $1 in
  state) [[ $2 == gamemode.mode ]] && { echo '{"signals": []}'; exit; }
    [[ -e $HOME/slow ]] && { touch "$HOME/reading"; sleep 1; echo '{"signals": [{"data": {"on": true}}]}'; exit; }
    [[ -e $HOME/game ]] || exit 1
    [[ $(<"$HOME/game") == yes ]] && echo '{"signals": [{"t": "game.running", "data": {"on": true}}]}' || echo '{"signals": []}' ;;
  emit) echo "${*:2}" >> "$HOME/sent"
    [[ $2 == gamemode.request && -e $HOME/after ]] && cp "$HOME/after" "$HOME/game"
    [[ $2 == gamemode.request && -e $HOME/cancel ]] && exit 1 || exit 0 ;;
esac
'''


@unittest.skipUnless(shutil.which("jq") and shutil.which("flock"), "needs jq and flock")
class GameMode(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for name in ("game-mode", "low-power"):
            shutil.copy(HERE / name, self.bin / name)
        for name, text in (("busctl", BUSCTL), ("signals", SIGNALS), ("qs", "#!/bin/sh\n")):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        # A battery, so low-power runs on a desktop and in CI too
        text = (self.bin / "low-power").read_text()
        (self.bin / "low-power").write_text(text.replace("has_battery() {", "has_battery() { return 0;", 1))
        self.put("profile", "balanced")
        self.put("game", "no")
        (self.home / ".cache/nightdrive").mkdir(parents=True)
        self.put(".cache/nightdrive/plugins", "files\ngames")

    def put(self, name, text):
        (self.home / name).write_text(text + "\n")

    def run_it(self, *args, script="game-mode", code=0):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}", "LANG": "C.UTF-8",
               "XDG_RUNTIME_DIR": str(self.home)}
        r = subprocess.run([str(self.bin / script), *args], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    def now(self):
        s = json.loads(self.run_it("status", "--json").stdout)
        return s["mode"], s["profile"]

    def game(self, runs):
        self.put("game", runs)
        self.run_it("follow")

    def asked(self):
        p = self.home / "sent"
        return [line.split()[1:3] for line in p.read_text().splitlines() if line.startswith("gamemode.request")] \
            if p.exists() else []

    def test_on_while_a_game_runs(self):
        self.run_it("playing", "--by", "games")
        self.assertEqual(self.now(), ("playing", "balanced"))
        self.assertEqual(self.asked(), [])                  # nothing turned on yet
        self.assertIn("gamemode.mode mode=playing --state --src game-mode", (self.home / "sent").read_text())
        self.game("yes")
        self.assertEqual(self.now(), ("playing", "performance"))
        self.game("no")
        self.assertEqual(self.now(), ("playing", "balanced"))
        self.assertEqual(self.asked(), [["on:=true", "by=game"], ["on:=false", "by=game"]])

    def test_back_to_the_profile_from_before(self):
        self.put("profile", "power-saver")
        self.run_it("playing")
        self.game("yes")
        self.game("no")
        self.assertEqual(self.now(), ("playing", "power-saver"))

    def test_the_users_profile_during_a_game_stays(self):
        self.run_it("playing")
        self.game("yes")
        self.put("profile", "balanced")
        self.run_it("follow")                                # the shell restarted: not turned on again
        self.assertEqual(self.now(), ("playing", "balanced"))
        self.put("profile", "power-saver")
        self.game("no")
        self.assertEqual(self.now(), ("playing", "power-saver"))
        self.game("yes")                                     # the next game has it again
        self.assertEqual(self.now(), ("playing", "performance"))

    def test_off_and_always_do_not_follow(self):
        for mode, profile in (("off", "balanced"), ("always", "performance")):
            self.run_it(mode)
            for runs in ("yes", "no"):
                self.game(runs)
                self.assertEqual(self.now(), (mode, profile))

    def test_picked_during_a_game(self):
        self.put("game", "yes")
        self.run_it("playing")
        self.assertEqual(self.now(), ("playing", "performance"))
        self.run_it("off")
        self.assertEqual(self.now(), ("off", "balanced"))

    def test_from_always(self):
        self.run_it("on")
        self.run_it("playing")                               # no game: off until one starts
        self.assertEqual(self.now(), ("playing", "balanced"))
        self.run_it("on")
        self.put("game", "yes")
        self.run_it("playing")                               # a game: stays on until it ends
        self.assertEqual(self.now(), ("playing", "performance"))
        self.game("no")
        self.assertEqual(self.now(), ("playing", "balanced"))

    def test_to_always_during_a_game(self):
        self.run_it("playing")
        self.game("yes")
        self.run_it("on")
        self.game("no")
        self.assertEqual(self.now(), ("always", "performance"))
        self.run_it("off")
        self.assertEqual(self.now(), ("off", "balanced"))

    def test_toggle(self):
        self.run_it("toggle")
        self.assertEqual(self.now()[0], "always")
        self.run_it("playing")
        self.run_it("toggle")
        self.assertEqual(self.now()[0], "off")

    def test_no_answer_from_the_bus_changes_nothing(self):
        self.run_it("playing")
        self.game("yes")
        (self.home / "game").unlink()
        self.run_it("follow")
        self.assertEqual(self.now(), ("playing", "performance"))

    def test_a_rules_no(self):
        self.run_it("playing")
        self.put("cancel", "")
        self.put("game", "yes")
        self.assertIn("a rule cancelled turning it on", self.run_it("follow", code=1).stderr)
        self.assertEqual(self.now(), ("playing", "balanced"))

    def test_the_game_ended_while_a_rule_held_it(self):
        self.run_it("playing")
        self.put("after", "no")
        self.game("yes")
        self.assertEqual(self.now(), ("playing", "balanced"))

    def test_a_rules_no_keeps_the_choice(self):
        """Picked during a game: what the rule stops is this game's, so the command says it is done"""
        self.put("cancel", "")
        self.put("game", "yes")
        r = self.run_it("playing", "--json")
        self.assertEqual(json.loads(r.stdout)["mode"], "playing")
        self.assertIn("a rule cancelled", r.stderr)

    def test_low_power_during_a_game(self):
        # Low Power Mode's way back would be performance, with no game to end it any more
        self.run_it("playing")
        self.game("yes")
        self.run_it("on", script="low-power")
        self.game("no")
        self.assertEqual(self.now(), ("playing", "power-saver"))
        self.run_it("off", "--by", "charger", script="low-power")
        self.assertEqual(self.now(), ("playing", "balanced"))

    def test_the_charger_during_a_game(self):
        for again in (False, True):      # Low Power Mode before the game, and turned on again during it
            with self.subTest(again=again):
                self.run_it("playing")
                self.run_it("on", script="low-power")
                self.game("yes")
                if again:
                    self.run_it("on", script="low-power")
                self.run_it("off", "--by", "charger", script="low-power")
                self.game("no")
                self.assertEqual(self.now(), ("playing", "balanced"))

    def test_low_power_over_always(self):
        for choice in ("playing", "off"):
            with self.subTest(choice=choice):
                self.run_it("on")
                self.run_it("on", script="low-power")
                self.run_it(choice)
                self.run_it("off", "--by", "charger", script="low-power")
                self.assertEqual(self.now(), (choice, "balanced"))

    def test_the_profile_not_read_as_the_game_ends(self):
        self.run_it("playing")
        self.game("yes")
        self.put("broken", "")
        self.game("no")                                      # waits for it a moment, then leaves it as it is
        (self.home / "broken").unlink()
        self.run_it("follow")
        self.assertEqual(self.now(), ("playing", "balanced"))

    def test_off_just_as_a_game_starts(self):
        self.run_it("playing")
        self.put("slow", "")
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}"}
        follow = subprocess.Popen([str(self.bin / "game-mode"), "follow"], env=env)
        end = time.monotonic() + 20
        while not (self.home / "reading").exists() and time.monotonic() < end:
            time.sleep(0.02)
        self.run_it("off")
        self.assertEqual(follow.wait(30), 0)
        self.assertEqual(self.now(), ("off", "balanced"))

    def test_without_the_games_app(self):
        self.run_it("playing")
        self.game("yes")
        self.put(".cache/nightdrive/plugins", "files")       # off during a game: nothing would tell of its end
        self.run_it("follow")
        self.assertEqual(self.now(), ("playing", "balanced"))
        self.assertIn("the Games app is off", self.run_it("playing").stderr)
        self.assertFalse(json.loads(self.run_it("status", "--json").stdout)["games"])

    def test_the_buss_own_answer(self):
        """The real bus's and the real command's, not the stand-in's"""
        bus = Bus().start()
        self.addCleanup(bus.stop)
        (self.bin / "signals").write_text(f'#!/bin/bash\nXDG_RUNTIME_DIR={bus.root} exec {sys.executable} -I {CLI} "$@"\n')
        self.run_it("playing")
        for on, profile in (("true", "performance"), ("false", "balanced")):
            subprocess.run([sys.executable, "-I", CLI, "emit", "game.running", f"on:={on}", "--state", "--src", "test"],
                           env=bus.env, check=True, timeout=20)
            self.run_it("follow")
            self.assertEqual(self.now(), ("playing", profile))


if __name__ == "__main__":
    unittest.main()

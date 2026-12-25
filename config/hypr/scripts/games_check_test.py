#!/usr/bin/env python3
"""`games check` (#5924): `.github/ci/check.py --test config/hypr/scripts/games_check_test.py`. No game and no Steam
runs: a stand-in desk has a clock of its own and plays each start as a script of what Steam logs and which windows come
when. Each way a start can go gives its result, the game is always closed, and the results are kept and reported."""

import contextlib
import io
import json
import os
import signal
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_check  # noqa: E402
import games_check_run as runner  # noqa: E402
import games_check_steam as steamlog  # noqa: E402

IN_VM = runner.in_vm        # the tests' windows say it themselves
STAMP = "[2026-12-24 23:00:00] "
GAME = {"id": "steam:620", "name": "Portal 2", "source": "steam", "state": "installed"}
OTHER = {"id": "steam:400", "name": "Portal", "source": "steam", "state": "installed"}
COMMAND = ("Game process added : AppID 620 \"/s/reaper SteamLaunch AppId=620 -- '/s/common/SLR_4'/_v2-entry-point "
           "--verb=run -- '{root}/steamapps/common/Proton - Experimental'/proton waitforexitandrun '/s/portal2.exe'\"")


def window(address="0x1", cls="steam_app_620", title="Portal 2", size=(1280, 720), **more):
    return {"address": address, "class": cls, "initialClass": cls, "title": title, "size": list(size), "pid": 1,
            "stableId": address, "xwayland": True, **more}


def ppm(shade, spot=0):
    """A 20 × 10 picture: a gradient from shade, or one colour when spot is None."""
    px = bytes(shade if spot is None else (shade + spot + 5 * i) % 256 for i in range(600))
    return b"P6\n20 10\n255\n" + px


class Desk:
    """at: {second: function}, run as the clock passes it. The game goes as its window is closed, unless stubborn."""

    def __init__(self, root, at, stubborn=False, frame=lambda t: ppm(0, int(t) * 7)):
        self.root, self.at, self.stubborn, self.frame = root, dict(at), stubborn, frame
        self.t, self.windows, self.calls = 0, [], []

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s
        for when in sorted(k for k in self.at if k <= self.t):
            self.at.pop(when)(self)

    def clients(self):
        return list(self.windows)

    def log(self, name, *lines):
        with open(os.path.join(self.root, "logs", steamlog.LOGS[name]), "a", encoding="utf-8") as f:
            f.writelines(STAMP + line + "\n" for line in lines)

    def start(self, appid):
        self.calls.append(f"start {appid}")

    def picture(self, client, scale, out="-", kind="ppm"):
        return self.frame(self.t) if out == "-" else b""

    def end(self, code=0):
        self.windows = [w for w in self.windows if w["address"] == "0xmine"]
        self.log("process", f"AppID 620 no longer tracking PID 7, exit code {code}", "Remove 620 from running list")

    def close(self, client):
        self.calls.append("close " + client["address"])
        if not self.stubborn:
            self.end()

    def kill(self, pids, appid, sig):
        self.calls.append(f"kill {sig} {pids}")
        if self.stubborn != "always":
            self.end(143)

    def locked(self):
        return False

    def stay_awake(self):
        self.calls.append("awake")

    def turn(self):
        return runner.gpu_turn.Turn()

    def rest(self):
        self.calls.append("rest")


def begin(d):
    d.log("console", 'GameAction [AppID 620, ActionID 2] : LaunchApp waiting for user response to ShowInterstitials ""',
          'GameAction [AppID 620, ActionID 2] : LaunchApp continues with user response "ShowInterstitials"',
          "GameAction [AppID 620, ActionID 2] : LaunchApp changed task to CreatingProcess with \"\"",
          "GameAction [AppID 620, ActionID 2] : LaunchApp waiting for user response to CreatingProcess \"\"",
          COMMAND.format(root=d.root))
    d.log("process", "AppID 620 adding PID 7 as a tracked process")


def show(*windows):
    return lambda d: d.windows.extend(windows)


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, "Steam")
        proton = os.path.join(self.root, "steamapps/common/Proton - Experimental")
        self.folder = os.path.join(self.root, "steamapps/common/Portal 2")
        for d in (os.path.join(self.root, "logs"), proton, self.folder):
            os.makedirs(d)
        with open(os.path.join(proton, "version"), "w", encoding="utf-8") as f:
            f.write("1797844437 experimental-11.0-20261221-x86_64\n")
        with open(os.path.join(self.root, "steamapps/appmanifest_620.acf"), "w", encoding="utf-8") as f:
            f.write('"AppState"\n{\n"appid" "620"\n"name" "Portal 2"\n"installdir" "Portal 2"\n}\n')
        for p in (mock.patch.dict(os.environ, {"XDG_STATE_HOME": os.path.join(tmp.name, "state")}),
                  mock.patch.object(runner, "emulator", lambda: "FEX 2604"),
                  mock.patch.object(runner, "in_vm", lambda c: c.get("vm", False)),
                  mock.patch.object(runner.games_running, "lineage", lambda *a: [])):
            p.start()
            self.addCleanup(p.stop)

    def check(self, at, **more):
        self.desk = Desk(self.root, at, **more)
        self.made = runner.Check(GAME, self.desk, self.root)
        return self.made.result()


class Results(Case):
    def test_plays(self):
        r = self.check({3: begin, 9: show(window())})
        self.assertEqual((r["result"], r["reason"], r["cause"], r["window_after"]), ("plays", "", "", 9))
        self.assertEqual(r["runs_on"], "Proton - Experimental (experimental-11.0-20261221-x86_64)")
        self.assertEqual(self.desk.calls, ["start 620", "close 0x1"])
        self.assertLess(self.desk.t, 60)

    def test_a_still_window_opens(self):
        r = self.check({3: begin, 9: show(window())}, frame=lambda t: ppm(40))
        self.assertEqual((r["result"], games_check.words(r)), ("opens", "Opens, its picture still"))

    def test_a_load_screen_is_waited_out(self):
        r = self.check({3: begin, 9: show(window())}, frame=lambda t: ppm(0, None) if t < 60 else ppm(0, int(t) * 7))
        self.assertEqual(r["result"], "plays")

    def test_a_line_of_text_on_an_empty_ground_isnt_the_game(self):
        """Dirt Town's "compiling shaders" (its dots moving) was taken for the game playing."""
        def loading(t):
            return b"P6\n20 10\n255\n" + bytes([20] * 570 + [200, 200, 200] * (int(t) // 2 % 4) + [20] * 12)[:600]
        r = self.check({3: begin, 9: show(window())}, frame=loading)
        self.assertEqual(r["result"], "opens")
        self.assertGreater(r["changes"], 5)
        r = self.check({3: begin, 9: show(window())}, frame=lambda t: loading(t) if t < 80 else ppm(0, int(t) * 7))
        self.assertEqual(r["result"], "plays")

    def test_a_launcher_isnt_the_game(self):
        """Cyberpunk's REDlauncher, whose video moves, was taken for the game playing."""
        r = self.check({3: begin, 9: show(window(title="REDlauncher"))})
        self.assertEqual(games_check.words(r), "Opens: its launcher, which waits for Play")
        r = self.check({3: begin, 9: show(window(title="REDlauncher")),
                        20: lambda d: d.windows.__setitem__(slice(None), [window("0x2")])})
        self.assertEqual((r["result"], r["detail"]), ("plays", ""))

    def test_a_launcher_that_can_be_skipped_is(self):
        with mock.patch.object(runner.subprocess, "Popen") as popen, \
                mock.patch.object(runner.shutil, "which", lambda c: c):
            runner.Desk().start("1091500")
            runner.Desk().start("620")
        self.assertEqual([c.args[0] for c in popen.call_args_list],
                         [["steam", "-applaunch", "1091500", "--launcher-skip"], ["steam", "steam://rungameid/620"]])

    def test_blank(self):
        r = self.check({3: begin, 9: show(window())}, frame=lambda t: ppm(0, None))
        self.assertEqual((r["result"], r["reason"]), ("fails", "blank"))

    def test_crash_with_what_it_printed(self):
        def die(d):
            d.log("output", "wine: Unhandled page fault on read access to 0000000000000000",
                  "ERROR: ld.so: object 'gameoverlayrenderer.so' from LD_PRELOAD cannot be preloaded: ignored.")
            d.end(5)
        r = self.check({3: begin, 9: show(window()), 15: die})
        self.assertEqual((r["reason"], r["detail"], r["cause"], r["exit_code"]), ("crash", "exit code 5", "proton", 5))
        self.assertEqual(r["log"], ["wine: Unhandled page fault on read access to 0000000000000000"])
        self.assertEqual(self.desk.calls, ["start 620"])     # nothing left to close

    def test_exits_before_a_window(self):
        r = self.check({3: begin, 9: lambda d: d.end(0)})
        self.assertEqual((r["reason"], games_check.words(r)), ("exit", "Fails: it closed by itself"))

    def test_started_again_by_its_launcher(self):
        r = self.check({3: begin, 9: lambda d: d.end(0), 14: begin, 20: show(window())})
        self.assertEqual(r["result"], "plays")

    def test_an_error_box_is_a_crash(self):
        r = self.check({3: begin, 9: show(window(title="Program Error"))})
        self.assertEqual((r["reason"], r["detail"]), ("crash", "Program Error"))

    def test_no_window(self):
        r = self.check({3: begin})
        # The exit code isn't the check's own kill's
        self.assertEqual((r["reason"], r["exit_code"]), ("no-window", None))
        self.assertEqual(self.desk.calls, ["start 620", "kill TERM [7]"])

    def test_steam_asks(self):
        ask = 'GameAction [AppID 620, ActionID 2] : LaunchApp waiting for user response to ShowEula ""'
        r = self.check({3: lambda d: d.log("console", ask)})
        self.assertEqual((r["reason"], r["detail"], r["cause"]),
                         ("no-start", "Steam waits for an answer: its licence", "steam"))
        self.assertIn("Steam may still open Portal 2", self.made.stuck)     # the user may answer it later

    def test_a_notice_that_stays(self):
        ask = 'GameAction [AppID 620, ActionID 2] : LaunchApp waiting for user response to ShowInterstitials ""'
        r = self.check({3: lambda d: d.log("console", ask)})
        self.assertIn("needs a controller", r["detail"])
        self.assertLess(self.desk.t, 60)

    def test_shaders_take_their_time(self):
        def shaders(d):
            step = "GameAction [AppID 620, ActionID 2] : LaunchApp "
            d.log("console", step + 'changed task to ProcessingShaderCache with ""',
                  step + 'waiting for user response to ProcessingShaderCache ""')
        r = self.check({3: shaders, 500: begin, 510: show(window())})
        self.assertEqual((r["result"], r["detail"], self.made.stuck), ("plays", "", ""))

    def test_no_picture_is_said(self):
        r = self.check({3: begin, 9: show(window())}, frame=lambda t: b"")
        self.assertEqual(games_check.words(r), "Opens, but no picture of its window could be taken")

    def test_steam_says_nothing(self):
        with self.assertRaises(runner.Stop):
            self.check({})

    def test_anticheat(self):
        os.makedirs(os.path.join(self.folder, "bin/EasyAntiCheat"))
        r = self.check({3: begin, 9: lambda d: d.end(1)})
        self.assertEqual((r["anticheat"], r["cause"]), ("Easy Anti-Cheat", "anti-cheat"))


class Windows(Case):
    def test_only_the_games_window(self):
        """A window of the user's that opens meanwhile, one there before and Steam's own aren't the game's."""
        steam = window("0x3", "steam", "Steam", (1900, 1000), vm=True)
        mine = window("0xmine", "firefox", "Mail", (1900, 1000))
        r = self.check({3: begin, 4: show(steam, mine)})
        self.assertEqual(r["reason"], "no-window")
        self.assertNotIn("close 0xmine", self.desk.calls)
        self.assertNotIn("close 0x3", self.desk.calls)

    def test_a_native_game_in_the_vm(self):
        r = self.check({3: begin, 9: show(window("0x5", "Splittown", vm=True))})
        self.assertEqual((r["result"], r["window"]["class"]), ("plays", "Splittown"))

    def test_one_that_stays_is_ended(self):
        r = self.check({3: begin, 9: show(window())}, stubborn=True)
        self.assertEqual(r["result"], "plays")
        self.assertEqual(self.desk.calls, ["start 620", "close 0x1", "kill TERM [7]"])

    def test_closed_when_interrupted(self):
        def interrupt(d):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.check({3: begin, 9: show(window()), 12: interrupt})
        self.assertIn("close 0x1", self.desk.calls)

    def test_a_second_interrupt_doesnt_leave_it_open(self):
        def interrupt(d):
            os.kill(os.getpid(), signal.SIGINT)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            self.check({3: begin, 9: show(window()), 12: interrupt, 14: interrupt}, stubborn=True)
        self.assertEqual(self.desk.calls[-1], "kill TERM [7]")
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_nothing_to_close_without_steam(self):
        with mock.patch.object(Desk, "start", side_effect=runner.Stop("Steam isn't installed")), \
                self.assertRaises(runner.Stop):
            self.check({})
        self.assertEqual((self.made.stuck, self.desk.t), ("", 0))

    def test_interrupted_before_it_came_up(self):
        def interrupt(d):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.check({5: interrupt, 10: begin})
        self.assertEqual((self.desk.calls, self.made.stuck), (["start 620", "kill TERM [7]"], ""))
        with self.assertRaises(KeyboardInterrupt):
            self.check({5: interrupt})
        self.assertIn("may still open", self.made.stuck)

    def test_in_vm_by_the_command_line(self):
        os.makedirs(os.path.join(self.root, "9"))
        for argv, there in ((b"/usr/bin/muvm\0--\0FEXBash\0", True), (b"kitty\0muvm\0", False)):
            with open(os.path.join(self.root, "9/cmdline"), "wb") as f:
                f.write(argv)
            self.assertEqual(IN_VM({"pid": 9, "xwayland": True}, self.root), there)
        self.assertFalse(IN_VM({"pid": 10, "xwayland": True}, self.root))


class Logs(Case):
    def test_older_lines_and_other_games_dont_count(self):
        path = os.path.join(self.root, "logs/gameprocess_log.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(STAMP + "AppID 620 adding PID 3 as a tracked process\n")
        run = steamlog.Run(self.root, "620")
        self.assertFalse(run.read().started)
        with open(path, "a", encoding="utf-8") as f:
            f.write(STAMP + "AppID 6200 adding PID 4 as a tracked process\n" + STAMP + "AppID 620 adding")
        self.assertFalse(run.read().started)
        with open(path, "a", encoding="utf-8") as f:
            f.write(" PID 5 as a tracked process\n")
        self.assertEqual(run.read().pids, {5})

    def test_a_log_begun_anew(self):
        path = os.path.join(self.root, "logs/gameprocess_log.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("x" * 500 + "\n")
        run = steamlog.Run(self.root, "620")
        with open(path, "w", encoding="utf-8") as f:
            f.write(STAMP + "AppID 620 adding PID 5 as a tracked process\n")
        self.assertTrue(run.read().started)

    def test_the_games_running(self):
        def after(*lines):
            with open(os.path.join(self.root, "logs/gameprocess_log.txt"), "w", encoding="utf-8") as f:
                f.writelines(STAMP + line + "\n" for line in lines)
            return steamlog.running(self.root)
        self.assertEqual(after("AppID 620 adding PID 5 as a tracked process"), {"620"})
        self.assertEqual(after("AppID 620 adding PID 5 as a tracked process", "Remove 620 from running list"), set())
        self.assertEqual(after("AppID 620 adding PID 5 as a tracked process", "Client version: 1"), set())

    def test_native_has_no_proton(self):
        self.assertEqual(steamlog.proton("'/s/common/SteamLinuxRuntime'/run -- /s/common/Splittown/run.sh"), "")
        self.assertEqual(steamlog.proton("/s/compatibilitytools.d/GE-Proton11-1/proton waitforexitandrun x"),
                         "GE-Proton11-1")


class Command(Case):
    def main(self, *args, as_json=False, games=(GAME, OTHER)):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = games_check.main(list(args), as_json, [dict(g) for g in games])
        return status, out.getvalue(), err.getvalue()

    def test_without_a_game_nothing_starts(self):
        with mock.patch.object(runner, "run", side_effect=AssertionError("ran")):
            status, out, _ = self.main(as_json=True)
        self.assertEqual((status, [g["id"] for g in json.loads(out)["unchecked"]]), (0, ["steam:620", "steam:400"]))

    def test_picks(self):
        for name in ("steam:620", "620", "portal 2"):
            with mock.patch.object(runner, "run", return_value=0) as run:
                self.main(name)
            self.assertEqual([g["id"] for g in run.call_args[0][0]], ["steam:620"])
        self.assertIn("No such game", self.main("doom")[2])
        self.assertEqual(self.main("--all", "620")[0], 2)
        desktop = {"id": "desktop:cold", "name": "Cold", "source": "desktop", "state": "installed"}
        self.assertIn("isn't Steam's", self.main("cold", games=(desktop,))[2])

    def test_kept_and_shown(self):
        desk = Desk(self.root, {3: begin, 9: show(window())})
        with mock.patch.object(runner, "ready"), mock.patch.object(runner.games_library, "steam_root", lambda: self.root), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runner.run([GAME], False, desk), 0)
        self.assertEqual((desk.calls[0], desk.calls[-1]), ("awake", "rest"))
        out = json.loads(self.main(as_json=True)[1])
        self.assertEqual([(r["id"], r["result"]) for r in out["results"]], [("steam:620", "plays")])
        self.assertEqual([g["id"] for g in out["unchecked"]], ["steam:400"])
        games = games_check.add_to([dict(GAME), dict(OTHER)])
        self.assertEqual((games[0]["check"]["label"], "check" in games[1]), ("Plays", False))

    def test_one_that_wont_close_is_kept_and_comes_last(self):
        desk = Desk(self.root, {3: begin, 9: show(window())}, stubborn="always")
        order = []
        with mock.patch.object(runner, "ready"), mock.patch.object(runner.games_library, "steam_root", lambda: self.root), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(runner.run([GAME, OTHER], False, desk), 1)
            self.assertIn("doesn't close", err.getvalue())
            self.assertEqual(games_check.load()["steam:620"]["result"], "plays")
            with mock.patch.object(runner, "Check", side_effect=lambda g, *a: order.append(g["id"]) or 1 / 0):
                with self.assertRaises(ZeroDivisionError):
                    runner.run([GAME, OTHER], False, desk)
        self.assertEqual(order, ["steam:400"])

    def test_ended_by_a_signal(self):
        def end(d):
            os.kill(os.getpid(), signal.SIGTERM)
        desk = Desk(self.root, {3: begin, 9: show(window()), 12: end}, stubborn="always")
        for sig in runner.SIGNALS:
            self.addCleanup(signal.signal, sig, signal.getsignal(sig))
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        with mock.patch.object(runner, "ready"), mock.patch.object(runner.games_library, "steam_root", lambda: self.root), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(runner.run([GAME], False, desk), 143)
        self.assertIn("doesn't close", err.getvalue())
        self.assertEqual(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)       # nohup's stays

    def test_no_desktop_no_check(self):
        with mock.patch.object(runner.shutil, "which", lambda c: c), \
                mock.patch.object(runner.subprocess, "run", return_value=mock.Mock(stdout="not set!")), \
                self.assertRaisesRegex(runner.Stop, "desktop doesn't answer"):
            runner.ready(Desk(self.root, {}), self.root)

    def test_only_a_game_in_sight_is_being_played(self):
        def ready(workspace):
            desk = Desk(self.root, {})
            desk.windows = [window(cls="cold", workspace={"name": workspace})]
            cold = {"id": "desktop:cold", "name": "Cold", "source": "desktop", "state": "installed"}
            with mock.patch.object(runner.shutil, "which", lambda c: c), \
                    mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-1"}), \
                    mock.patch.object(runner.steamlog, "steam_runs", lambda: False), \
                    mock.patch.object(runner.games_library, "all_games", lambda: [cold]), \
                    mock.patch.object(runner.subprocess, "run", return_value=mock.Mock(stdout="[1]")):
                runner.ready(desk, self.root)
        ready("special:shots")
        with self.assertRaisesRegex(runner.Stop, "A game is running"):
            ready("1")

    def test_awake_only_while_it_lives(self):
        """The inhibitor ends as its pipe closes, which a killed check's does too."""
        folder = os.path.join(self.root, "bin")
        os.makedirs(folder)
        with open(os.path.join(folder, "systemd-inhibit"), "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexec cat\n")
        os.chmod(os.path.join(folder, "systemd-inhibit"), 0o755)
        with mock.patch.dict(os.environ, {"PATH": folder + ":" + os.environ["PATH"]}):
            desk = runner.Desk()
            desk.stay_awake()
        self.assertIsNone(desk.inhibitor.poll())
        desk.rest()
        self.assertEqual(desk.inhibitor.wait(10), 0)

    def test_a_broken_file_is_no_results(self):
        os.makedirs(games_check.state_dir())
        for text in ("{", "[]", '{"games": [1]}', '{"games": {"steam:1": {"result": "odd"}}}'):
            with open(games_check.state_file(), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(games_check.load(), {})


if __name__ == "__main__":
    unittest.main()

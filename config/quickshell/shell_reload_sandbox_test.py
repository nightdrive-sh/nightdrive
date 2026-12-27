#!/usr/bin/env python3
"""The desktop's own shell ends on the new version after many files change at once (#6088), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/quickshell/shell_reload_sandbox_test.py
    nightdrive sandbox exec python3 nightdrive/config/quickshell/shell_reload_sandbox_test.py --compare

The sandbox's shell is moved to a git checkout of its own (a copy of config/quickshell, as the repo is read-only there),
and that changes under it, ROUNDS times each:

- landing: `git merge --ff-only`, as a Tasks landing does it: every tenth file of the shell and its kit, the ones
  below, a component that is new (and its line in qmldir) and one that goes;
- slow: the same change file by file, each gone for a moment before it is written, as git does on a loaded computer;
- pair: two files saved almost at once, as an editor or an agent's two edits do.

After each the shell is asked which version of six files it runs (shell.qml, two singletons, two components from qmldir,
one of the kit), and it must be what the files say. --compare runs the same without the shell's AppReload, on
Quickshell's own watcher: the repro. That one reloads on each write; a reload that comes while a file is gone fails, and
as it then watches only the files that are there, the one that comes back isn't watched any more: the shell stays on
the old version, and later saves of that file do nothing either. It takes the sandbox's bar over, and puts it back at
the end."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
DESKTOP_SHELL = os.path.join(HERE, "..", "hypr", "scripts", "desktop-shell")
LINK = os.path.expanduser("~/.config/quickshell")
ROUNDS = 10
SETTLE = 10             # seconds at most for the new version to be there
RELOAD = "    Kit.AppReload {}"
GONE = (0.002, 0.01, 0.05, 0.15, 0.3)       # seconds a file is missing before it is written again; a round takes one
GAP = (0, 0.03, 0.3, 0.1)                   # seconds between two files; not as many, so that the pairs of them vary
# file: what its version is read as in shell.qml's probe
PROBED = {"Theme.qml": "Theme.v6088", "Icons.qml": "Icons.v6088", "Sh.qml": "probeSh.v6088",
          "ClipCopy.qml": "probeClip.v6088", "kit/AppBlankTap.qml": "probeKit.v6088"}


def read(path):
    with open(path) as f:
        return f.read()


def save(path, text):
    with open(path, "w") as f:
        f.write(text)


def sh(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def with_version(text, v):
    """A file's root object with `property string v6088` in it"""
    lines = [line for line in text.split("\n") if "v6088:" not in line]
    at = next(i for i, line in enumerate(lines) if line and line[0].isupper() and line.rstrip().endswith("{"))
    lines.insert(at + 1, f'    readonly property string v6088: "{v}"')
    return "\n".join(lines)


class Desk:
    """The sandbox's shell on a checkout of its own"""

    def __init__(self, fix):
        self.root = tempfile.mkdtemp(prefix="reload6088-")
        self.dir = os.path.join(self.root, "config", "quickshell")
        shutil.copytree(HERE, self.dir, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*_test.py", "local"))
        self.shell = read(self.path("shell.qml"))
        if not fix:
            self.shell = "\n".join(line for line in self.shell.split("\n") if not line.startswith(RELOAD))
        for name, text in self.version("0").items():
            save(self.path(name), text)
        self.git("init", "-q", "-b", "dev")
        self.commit("0")
        self.was = os.readlink(LINK)
        self.point(self.dir)
        if not self.wait(30):
            log = sh("qs", "log").stdout
            self.close()
            raise RuntimeError("the shell didn't start on its copy:\n" + log[-2000:])

    def path(self, name):
        return os.path.join(self.dir, name)

    def git(self, *cmd, at=None):
        p = sh("git", "-C", at or self.root, "-c", "user.name=t", "-c", "user.email=t@t", *cmd)
        if p.returncode:
            raise RuntimeError(p.stderr)

    def commit(self, v, at=None):
        self.git("add", "-A", at=at)
        self.git("commit", "-q", "-m", v, at=at)

    def point(self, where):
        os.unlink(LINK)
        os.symlink(where, LINK)
        subprocess.run([DESKTOP_SHELL, "restart"])      # not 0 when no shell ran to be killed: it starts one all the same
        time.sleep(3)

    def version(self, v):
        """name: text of the probed files at version v, shell.qml with the component only this version has"""
        out = {n: with_version(read(self.path(n)), v) for n in PROBED}
        probe = (f'    Sh {{ id: probeSh }}\n    ClipCopy {{ id: probeClip }}\n    Kit.AppBlankTap {{ id: probeKit }}\n'
                 f'    Probe{v} {{ id: probeNew }}\n    IpcHandler {{\n        target: "probe6088"\n'
                 f'        function versions(): string {{ return ["{v}", {", ".join(PROBED.values())}].join(" ") }}\n    }}\n')
        end = self.shell.rindex("}")
        out["shell.qml"] = self.shell[:end] + probe + "}\n"
        out[f"Probe{v}.qml"] = "import QtQuick\nQtObject {}\n"
        own = [line for line in read(self.path("qmldir")).split("\n") if not line.startswith("Probe")]
        out["qmldir"] = "\n".join([f"Probe{v} 1.0 Probe{v}.qml"] + own)      # listed there, or it isn't a type
        return out

    def change(self, v, d):
        """name: text of all that version v changes in d, None for the component that goes"""
        out = self.version(v)
        out[f"Probe{int(v) - 1}.qml"] = None
        files = sorted(os.path.join(sub, n) for sub in ("", "kit", "prefs") for n in os.listdir(os.path.join(d, sub))
                       if n.endswith((".qml", ".js")) and not os.path.islink(os.path.join(d, sub, n)))
        for n in files[::10]:
            out.setdefault(n, read(os.path.join(d, n)) + f"\n// {v}\n")
        return out

    def landing(self, v):
        """The next version made on a branch in a worktree beside, then fast-forwarded into the running checkout"""
        side = self.root + "-side"
        self.git("worktree", "add", "-q", "-b", f"task/{v}", side)
        d = os.path.join(side, "config", "quickshell")
        for name, text in self.change(v, d).items():
            if text is None:
                os.unlink(os.path.join(d, name))
            else:
                save(os.path.join(d, name), text)
        self.commit(v, side)
        self.git("worktree", "remove", "--force", side)
        self.git("merge", "-q", "--ff-only", f"task/{v}")

    def slow(self, v):
        for name, text in sorted(self.change(v, self.dir).items()):
            self.replace(name, text, GONE[int(v) % len(GONE)])
            time.sleep(GAP[int(v) % len(GAP)])

    def pair(self, v):
        first, second = [(a, b) for a in PROBED for b in PROBED if a != b][int(v) * 3 % 20]
        texts = {n: with_version(read(self.path(n)), v) for n in (first, second)}
        for name in (first, second):
            self.replace(name, texts[name], GONE[int(v) % len(GONE)])
            time.sleep(GAP[int(v) % len(GAP)])

    def replace(self, name, text, gone):
        """As git and most editors write: the old file goes, a new one comes"""
        if os.path.exists(self.path(name)):
            os.unlink(self.path(name))
        time.sleep(gone)
        if text is not None:
            save(self.path(name), text)

    def written(self):
        """The versions in the files, in the order versions() gives them"""
        return [re.search(r'return \["(\w+)"', read(self.path("shell.qml"))).group(1)] + [
            re.search(r'v6088: "(\w+)"', read(self.path(n))).group(1) for n in PROBED]

    def versions(self):
        return sh("qs", "ipc", "call", "probe6088", "versions").stdout.split()

    def wait(self, limit=SETTLE):
        """Whether the shell comes to run what is written"""
        want, end = self.written(), time.monotonic() + limit
        while time.monotonic() < end:
            if self.versions() == want:
                time.sleep(1.5)                 # and it stays: no older set loaded after it
                if self.versions() == want:
                    return True
            time.sleep(0.2)
        return False

    def log(self):
        text = sh("qs", "log").stdout
        return text.count("Reloading configuration"), text.count("Failed to load configuration")

    def close(self):
        self.point(self.was)
        shutil.rmtree(self.root, ignore_errors=True)


def scenario(fix, kind, rounds=ROUNDS):
    desk = Desk(fix)
    try:
        out = {"new": 0, "stale": [], "reloads": 0, "failed": 0}
        for i in range(1, rounds + 1):
            before = desk.log()
            getattr(desk, kind)(str(i))
            if desk.wait():
                out["new"] += 1
            else:
                out["stale"].append({"round": i, "written": desk.written(), "runs": desk.versions()})
            after = desk.log()
            out["reloads"] += after[0] - before[0]
            out["failed"] += after[1] - before[1]
        return out
    finally:
        desk.close()


class InShell(unittest.TestCase):
    def test_the_shell_has_it(self):
        """--compare takes this line away, and CI, where the rest is skipped, sees at least that it is there"""
        self.assertEqual(sum(line.startswith(RELOAD) for line in read(os.path.join(HERE, "shell.qml")).split("\n")), 1)


@unittest.skipUnless(IN_SANDBOX, "restarts the desktop's shell: only in the sandbox (nightdrive sandbox exec)")
class ShellReload(unittest.TestCase):
    def always_new(self, kind):
        out = scenario(True, kind)
        self.assertEqual((out["new"], out["failed"]), (ROUNDS, 0), out)
        self.assertEqual(out["reloads"], ROUNDS, out)       # one for each change, not one for each file

    def test_landing(self):
        self.always_new("landing")

    def test_slow_landing(self):
        self.always_new("slow")

    def test_two_files_at_once(self):
        self.always_new("pair")

    def test_broken_then_mended(self):
        """A finished change that doesn't load leaves the old version running, and the one that mends it still loads"""
        desk = Desk(True)
        try:
            good = with_version(read(desk.path("Sh.qml")), "1")
            for _ in range(2):
                desk.replace("Sh.qml", good + "\n}\n", 0.01)
                time.sleep(9)       # Quickshell's popup of the failure keeps IPC from answering for 5.5 s (#5291)
                self.assertEqual(desk.versions()[3], "0")
            self.assertGreaterEqual(desk.log()[1], 1)
            desk.replace("Sh.qml", good, 0.01)
            self.assertTrue(desk.wait(), desk.versions())
        finally:
            desk.close()


if __name__ == "__main__":
    if "--compare" in sys.argv:
        if not IN_SANDBOX:
            sys.exit("only in the sandbox: nightdrive sandbox exec python3 …/shell_reload_sandbox_test.py --compare")
        for kind in ("landing", "slow", "pair"):
            for fix in (False, True):
                print(kind, "with AppReload:" if fix else "Quickshell's own:", json.dumps(scenario(fix, kind)), flush=True)
    else:
        unittest.main()

#!/usr/bin/env python3
"""Web apps in the default browser (#1916: webapp-browser, webapp-add, webapp-links, webapp-links-host, webapp-remove).
`.github/ci/check.py --test config/hypr/scripts/webapp_browser_test.py`. Everything in a throwaway home with stub
browsers, gio, curl and notify-send: no browser is started and no real web app touched."""
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
BROWSERS = {"chromium-browser": "chromium-browser", "brave-origin": "brave-origin-stable",
            "google-chrome": "google-chrome-stable", "microsoft-edge": "microsoft-edge-stable",
            "vivaldi-stable": "vivaldi-stable", "firefox": "firefox"}


class Home(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.bin, self.share = self.home / "bin", self.home / "usr/share"
        self.apps = self.home / ".local/share/applications"
        self.profiles = self.home / ".local/share/webapps"
        for d in (self.bin, self.share / "applications", self.apps):
            d.mkdir(parents=True)
        self.stub("gio", 'echo "Default application for “$2”: $(cat "$HOME/default")"')
        self.stub("curl", "exit 1")
        self.stub("notify-send", 'printf "%s\\n" "$@" >> "$HOME/notified"')
        self.stub("xdg-mime", 'cat "$HOME/default"')
        self.stub("systemd-run", 'printf "%s\\n" "$*" >> "$HOME/units"')
        self.stub("xdg-open", 'echo "$1" >> "$HOME/opened"')
        for app, prog in BROWSERS.items():
            self.stub(prog, "exit 0")
            self.entry(app, f"{self.bin}/{prog} %U")
        self.default("firefox")
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        self.env = dict(env, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", NIGHTDRIVE_PROGRAMS="0",
                        XDG_DATA_DIRS=str(self.share), XDG_RUNTIME_DIR=str(self.home / "run"))

    def stub(self, name, body):
        (self.bin / name).write_text("#!/bin/bash\n" + body + "\n")
        (self.bin / name).chmod(0o755)

    def entry(self, app, exe):
        (self.share / f"applications/{app}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName={app.title()}\nExec={exe}\nMimeType=x-scheme-handler/https;\n")

    def default(self, app):
        (self.home / "default").write_text(app + ".desktop\n" if app else "")

    def run_script(self, name, *args, **kw):
        return subprocess.run([str(HERE / name), *args], env=self.env, capture_output=True, text=True, check=True, **kw).stdout

    def add(self, name="Slack", url="https://app.slack.com/client"):
        self.run_script("webapp-add", name, url, "some-icon")

    def keys(self, slug="slack"):
        text = (self.apps / f"webapp-{slug}.desktop").read_text()
        return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)

    def assertOpensIn(self, prog, brand, folder, slug="slack"):
        k = self.keys(slug)
        self.assertEqual(k["Exec"].split()[0], prog)
        self.assertTrue(k["StartupWMClass"].startswith(brand + "-"), k["StartupWMClass"])
        profile = self.profiles / slug / folder
        self.assertEqual(k["Exec"].split()[-1], f"--user-data-dir={profile}")
        self.assertTrue((profile / "NativeMessagingHosts/sh.nightdrive.webapp_links.json").exists())


class Add(Home):
    def test_opens_in_each_chromium_based_default(self):
        for app, brand, folder in (("brave-origin", "brave", "brave-origin"), ("google-chrome", "chrome", "google-chrome"),
                                   ("microsoft-edge", "msedge", "microsoft-edge"), ("vivaldi-stable", "vivaldi", "vivaldi")):
            with self.subTest(app):
                self.default(app)
                self.add()
                self.assertOpensIn(f"{self.bin}/{BROWSERS[app]}", brand, folder)
                self.assertEqual(self.keys()["StartupWMClass"], f"{brand}-app.slack.com__client-Default")
                self.assertIn(f"--load-extension={self.home}/.config/hypr/webapp-links", self.keys()["Exec"])

    def test_chromium_for_firefox_chromium_a_flatpak_and_none(self):
        self.entry("com.brave.Browser", "/usr/bin/flatpak run --command=brave com.brave.Browser @@u %U @@")
        self.entry("gone", "/nowhere/brave-origin %U")
        self.entry("brave-notes", f"{self.bin}/firefox %U")      # a name is no proof: its Exec is
        for app in ("firefox", "chromium-browser", "com.brave.Browser", "gone", "brave-notes", "not-installed", ""):
            with self.subTest(app):
                self.default(app)
                self.add()
                self.assertOpensIn("chromium-browser", "chrome", "")

    def test_brave_gets_the_links_host_where_it_looks(self):
        self.default("brave-origin")
        self.add()
        host = self.home / ".config/BraveSoftware/Brave-Origin/NativeMessagingHosts/sh.nightdrive.webapp_links.json"
        self.assertEqual(json.loads(host.read_text())["name"], "sh.nightdrive.webapp_links")


    def test_the_profile_is_the_written_browsers_when_the_default_changes_meanwhile(self):
        self.stub("gio", 'n=$(cat "$HOME/n" 2>/dev/null); echo 1 > "$HOME/n"; [[ -n $n ]] || '
                         'echo "Default application for “$2”: brave-origin.desktop"')
        self.add()
        self.assertOpensIn(f"{self.bin}/brave-origin-stable", "brave", "brave-origin")


class Move(Home):
    def test_there_and_back_keeps_each_browsers_profile_and_the_rest_of_the_file(self):
        self.add()
        self.add("Maps", "https://maps.example/a%20b?q=1")
        with open(self.apps / "webapp-slack.desktop", "a") as f:
            f.write("NoDisplay=true\nX-Nightdrive-Hidden=true\n")
        before = {s: self.keys(s) for s in ("slack", "maps")}
        (self.profiles / "slack/Cookies").write_text("chromium's")
        self.run_script("default-apps", "set", "browser", "brave-origin.desktop")
        self.default("nightdrive-newwindow-brave-origin")          # what gio says from now on
        self.run_script("webapp-browser", "move")
        for slug in before:
            self.assertOpensIn(f"{self.bin}/brave-origin-stable", "brave", "brave-origin", slug)
        self.assertEqual(self.keys()["X-Nightdrive-Hidden"], "true")
        self.assertIn("--app=https://maps.example/a%%20b?q=1 ", self.keys("maps")["Exec"])
        self.default("firefox")
        self.run_script("webapp-browser", "move")
        self.assertEqual({s: self.keys(s) for s in before}, before)
        self.assertEqual((self.profiles / "slack/Cookies").read_text(), "chromium's")

    def test_set_browser_and_refresh_move_them(self):
        self.add()
        self.default("brave-origin")
        self.run_script("default-apps", "set", "browser", "brave-origin")
        self.assertOpensIn(f"{self.bin}/brave-origin-stable", "brave", "brave-origin")
        self.assertIn("Web apps open in Brave-Origin", (self.home / "notified").read_text())
        (self.home / "notified").unlink()
        self.default("firefox")
        self.assertIn("Web apps open in Chromium", self.run_script("default-apps", "refresh"))
        self.assertOpensIn("chromium-browser", "chrome", "")
        self.assertEqual(self.run_script("default-apps", "refresh"), "")       # moved already: nothing to say
        self.assertFalse((self.home / "notified").exists())                    # an update says it in its own output

    def test_set_browser_fails_when_they_cant_be_moved(self):
        self.add()
        self.default("brave-origin")
        self.apps.joinpath("webapp-slack.desktop.tmp").mkdir()                 # where the new file would be written
        r = subprocess.run([str(HERE / "default-apps"), "set", "browser", "brave-origin"], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("the web apps couldn't be moved to it", r.stderr)

    def test_no_default_found_leaves_a_browser_that_works(self):
        self.default("brave-origin")
        self.add()
        self.default("")
        self.run_script("webapp-browser", "move")
        self.assertOpensIn(f"{self.bin}/brave-origin-stable", "brave", "brave-origin")
        (self.bin / "brave-origin-stable").unlink()                            # uninstalled: it would open nothing
        self.run_script("webapp-browser", "move")
        self.assertOpensIn("chromium-browser", "chrome", "")

    def test_the_users_own_entries_stay(self):
        own = {"webapp-a.desktop": "[Desktop Entry]\nExec=firefox --app=https://a.example --user-data-dir=/x\n",
               "webapp-b.desktop": "[Desktop Entry]\nExec=chromium-browser --app=https://b.example --user-data-dir=/my/own\n"}
        for name, text in own.items():
            (self.apps / name).write_text(text)
        self.default("brave-origin")
        self.run_script("webapp-browser", "move")
        for name, text in own.items():
            self.assertIn(text.splitlines()[1].split()[0], (self.apps / name).read_text())
        self.assertIn("--user-data-dir=/my/own", (self.apps / "webapp-b.desktop").read_text())


class Origin(Home):
    """Brave Origin's buy-or-free page in each new profile."""

    def add_with(self, own):
        state = self.home / ".config/BraveSoftware/Brave-Origin/Local State"
        state.parent.mkdir(parents=True, exist_ok=True)
        if own is not None:
            state.write_text(json.dumps({"brave": {"origin": own}}))
        self.default("brave-origin")
        self.add()
        return self.profiles / "slack/brave-origin/Local State"

    def test_an_answer_given_in_the_users_own_goes_along_as_the_free_one(self):
        seeded = self.add_with({"purchase_validated": True})
        self.assertEqual(json.loads(seeded.read_text()), {"brave": {"origin": {"free_tier_accepted": True}}})

    def test_not_answered_is_left_for_origin_to_ask(self):
        for own in (None, {}, {"free_tier_accepted": False}):
            with self.subTest(own):
                self.assertFalse(self.add_with(own).exists())

    def test_a_profile_in_use_is_not_written_over(self):
        used = self.profiles / "slack/brave-origin/Local State"
        used.parent.mkdir(parents=True)
        used.write_text("{}")
        self.add_with({"free_tier_accepted": True})
        self.assertEqual(used.read_text(), "{}")


class Links(Home):
    def open(self, url):
        msg = json.dumps({"url": url}).encode()
        out = subprocess.run([str(HERE / "webapp-links-host")], input=struct.pack("=I", len(msg)) + msg, env=self.env,
                             capture_output=True, check=True).stdout
        return json.loads(out[4:])["opened"]

    def test_a_link_goes_to_the_default_browser_whichever_it_is(self):
        for app in ("brave-origin", "chromium-browser", "firefox"):
            self.default(app)
            self.assertTrue(self.open("https://other.example/"), app)
        self.assertFalse(self.open("file:///etc/passwd"))
        self.default("")
        self.assertFalse(self.open("https://other.example/"))


class Classes(unittest.TestCase):
    """The places that know a web app by its window class know it in every browser."""

    def test_background_apps(self):
        loader = SourceFileLoader("background_apps", str(HERE / "background-apps"))
        bg = module_from_spec(spec_from_loader("background_apps", loader))
        loader.exec_module(bg)
        for regex in (r"^chrome-app\.slack\.com", r"^(brave-app\.slack\.com__client-Default|webapp-slack)$"):
            wide = bg.any_browser(regex)
            for brand in ("chrome", "brave", "msedge", "vivaldi"):
                self.assertTrue(re.search(wide, brand + "-app.slack.com__client-Default"), wide)
            self.assertEqual(bg.any_browser(wide), wide)
        self.assertEqual(bg.any_browser(r"^google-chrome-beta$"), r"^google-chrome-beta$")


    def test_plain_class_in_quickshell(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        js = (HERE / "../../quickshell/WebappClass.js").read_text().replace(".pragma library", "")
        out = subprocess.run([node, "-e", js + ";console.log(JSON.stringify(['brave-a.b__-Default','chrome-a.b__-Default',"
                              "'brave-origin','Slack',undefined].map(plain)))"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), ["chrome-a.b__-default"] * 2 + ["brave-origin", "slack", ""])


class Links(unittest.TestCase):
    def test_only_the_users_click_leaves_the_app(self):
        """A page's own a.click() would open tabs in the default browser, past Chromium's popup blocker"""
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        js = """const sent = [], on = {};
globalThis.Element = class {};
globalThis.window = { addEventListener: (n, f) => { on[n] = f; } };
globalThis.document = { querySelector: () => null };
globalThis.location = new URL("https://app.example/");
globalThis.chrome = { runtime: { sendMessage: m => sent.push(m.open) } };
const a = { href: "https://other.example/x", target: "_blank", hasAttribute: () => false };
const click = isTrusted => on.click({ type: "click", button: 0, isTrusted, target: Object.assign(new Element(), { closest: () => a }),
                                      preventDefault() {}, stopImmediatePropagation() {} });
""" + (HERE.parent / "webapp-links/content.js").read_text().replace('"use strict";', "") + """
click(false); const own = sent.length; click(true); console.log(JSON.stringify([own, sent]));"""
        out = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [0, ["https://other.example/x"]])


class OldWindow(Home):
    """A web app moved to Brave whose window still is Chromium's: brought up, not started a second time."""

    def test_focused(self):
        self.stub("hyprctl", """[[ $* == *clients* ]] && echo '[{"address":"0xabc","class":"chrome-ha.local__-Default",'\
'"initialClass":"chrome-ha.local__-Default","focusHistoryID":0,"workspace":{"name":"1"}}]' || echo "$*" >> "$HOME/hypr"
""")
        link = self.home / ".config/hypr"
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(HERE.parent)
        self.stub("started", 'touch "$HOME/started"')
        self.stub("gtk-launch", 'touch "$HOME/started"')
        cls = "brave-ha.local__-Default"
        for args in (("launch-or-focus", f"^{cls}$", "started"), ("launch-or-focus", f"(?i)^({re.escape(cls)}|x)$", "started"),
                     ("focus-app", "Home Assistant", "webapp-home-assistant", cls)):
            with self.subTest(args):
                (self.home / "hypr").unlink(missing_ok=True)
                self.run_script(*args)
                self.assertIn("0xabc", (self.home / "hypr").read_text())
                self.assertFalse((self.home / "started").exists())


if __name__ == "__main__":
    unittest.main()

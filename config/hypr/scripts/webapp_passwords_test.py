#!/usr/bin/env python3
"""1Password's extension in web apps (#6378: webapp_passwords.py, webapp-browser, webapp-links' background).
`.github/ci/check.py --test config/hypr/scripts/webapp_passwords_test.py`. In webapp_browser_test's throwaway home, with a
made-up extension and app: no real browser, extension or 1Password is touched."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import webapp_browser_test as base  # noqa: E402
import webapp_passwords  # noqa: E402

STABLE, BETA = webapp_passwords.EXTENSIONS
HOST = "com.1password.1password.json"


class Passwords(base.Home):
    def setUp(self):
        super().setUp()
        self.default("brave-origin")
        self.own = self.home / ".config/BraveSoftware/Brave-Origin"
        self.prof = self.profiles / "slack/brave-origin"

    def extension(self, own=None, ext=STABLE, version="8.1.0.0_0", profile="Default"):
        d = (own or self.own) / profile / "Extensions" / ext / version
        d.mkdir(parents=True)
        (d / "manifest.json").write_text("{}")
        ((own or self.own) / "Local State").write_text("{}")

    def app(self, own=None):
        self.stub("1Password-BrowserSupport", "exit 0")
        hosts = (own or self.own) / "NativeMessagingHosts"
        hosts.mkdir(parents=True, exist_ok=True)
        (hosts / HOST).write_text(json.dumps({"path": str(self.bin / "1Password-BrowserSupport")}))

    def given(self, prof=None):
        return sorted(p.name for p in ((prof or self.prof) / "External Extensions").glob("*"))

    def prepare(self):
        return self.run_script("webapp-browser", "prepare")

    def test_a_new_web_app_gets_it_from_the_web_store(self):
        self.extension()
        self.app()
        self.add()
        self.assertEqual(self.given(), [STABLE + ".json"])
        text = (self.prof / "External Extensions" / (STABLE + ".json")).read_text()
        self.assertEqual(json.loads(text), {"external_update_url": "https://clients2.google.com/service/update2/crx"})

    def test_an_installed_one_gets_it_and_keeps_its_own_files(self):
        self.add()
        self.assertEqual(self.given(), [])
        (self.prof / "Default/Preferences").write_text('{"browser":{"enable_spellchecking":true},"mine":1}')
        self.extension(profile="Profile 2")
        self.app()
        self.prepare()
        self.assertEqual(self.given(), [STABLE + ".json"])
        self.assertEqual(json.loads((self.prof / "Default/Preferences").read_text())["mine"], 1)

    def test_an_update_of_the_users_own_changes_nothing(self):
        self.extension()
        self.app()
        self.add()
        path = self.prof / "External Extensions" / (STABLE + ".json")
        before = path.stat().st_ino, path.read_text()
        shutil.rmtree(self.own / "Default/Extensions" / STABLE)
        self.extension(version="8.2.0.0_0")
        self.prepare()
        self.assertEqual((path.stat().st_ino, path.read_text()), before)

    def test_nothing_without_the_extension_or_the_app(self):
        self.app()
        self.add()
        self.assertEqual(self.given(), [])
        self.assertFalse(os.path.lexists(self.prof / "NativeMessagingHosts" / HOST))
        self.extension()
        for host in ("not json", "[]", '{"path": "/nowhere/1Password-BrowserSupport"}', None):
            with self.subTest(host):
                path = self.own / "NativeMessagingHosts" / HOST
                path.write_text(host) if host else path.unlink()
                self.prepare()
                self.assertEqual(self.given(), [])

    def test_the_app_away_for_its_update_takes_nothing_the_extension_gone_does(self):
        self.extension()
        self.app()
        self.add()
        (self.bin / "1Password-BrowserSupport").unlink()
        self.prepare()
        self.assertEqual(self.given(), [STABLE + ".json"])
        shutil.rmtree(self.own / "Default/Extensions" / STABLE)
        (self.prof / "External Extensions/other.json").write_text("{}")
        self.prepare()
        self.assertEqual(self.given(), ["other.json"])
        self.assertFalse(os.path.lexists(self.prof / "NativeMessagingHosts" / HOST))

    def test_a_browser_folder_that_is_gone_takes_nothing(self):
        self.extension()
        self.app()
        self.add()
        shutil.rmtree(self.own)
        self.prepare()
        self.assertEqual(self.given(), [STABLE + ".json"])

    def test_the_beta_when_the_user_has_only_that(self):
        self.extension(ext=BETA)
        self.app()
        self.add()
        self.assertEqual(self.given(), [BETA + ".json"])
        self.extension()                    # the stable one beside it: one of the two, as they fill over each other
        self.prepare()
        self.assertEqual(self.given(), [STABLE + ".json"])

    def test_chromium_gets_the_apps_host_in_the_profile_too(self):
        own = self.home / ".config/chromium"
        self.default("firefox")
        self.extension(own)
        self.app(own)
        self.add()
        host = self.profiles / "slack/NativeMessagingHosts" / HOST
        self.assertEqual(self.given(self.profiles / "slack"), [STABLE + ".json"])
        self.assertEqual(json.loads(host.read_text())["path"], str(self.bin / "1Password-BrowserSupport"))

    def test_a_move_follows_the_new_browser(self):
        self.default("firefox")
        self.add()
        self.extension()
        self.app()
        self.default("brave-origin")
        self.run_script("webapp-browser", "move")
        self.assertEqual(self.given(), [STABLE + ".json"])
        self.assertEqual(self.given(self.profiles / "slack"), [])       # Chromium's own has none

    def test_none_for_chrome_which_doesnt_read_the_folder(self):
        own = self.home / ".config/google-chrome"
        self.default("google-chrome")
        self.extension(own)
        self.app(own)
        self.add()
        self.assertEqual(self.given(self.profiles / "slack/google-chrome"), [])

    def test_one_that_cant_be_written_doesnt_hold_up_the_others(self):
        self.add()
        self.add("Teams", "https://teams.example")
        self.extension()
        self.app()
        (self.prof / "External Extensions").write_text("in the way")
        self.assertIn("isn't set up in " + str(self.prof), self.prepare())
        self.assertEqual(self.given(self.profiles / "teams/brave-origin"), [STABLE + ".json"])

    def test_a_profile_that_cant_be_made_doesnt_hold_up_the_others(self):
        self.add()
        self.add("Teams", "https://teams.example")
        self.extension()
        self.app()
        (self.own / "Local State").write_text('{"brave":{"origin":{"free_tier_accepted":true}}}')
        shutil.rmtree(self.prof)
        self.prof.write_text("in the way")
        self.assertIn("in " + str(self.prof), self.prepare())
        self.assertEqual(self.given(self.profiles / "teams/brave-origin"), [STABLE + ".json"])


class Welcome(unittest.TestCase):
    """The links extension closes 1Password's welcome page: the first in a profile, no other page or later one."""

    def closed(self, *tabs):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        links = HERE.parent / "webapp-links"
        name = json.loads((links / "manifest.json").read_text())["background"]["service_worker"]
        js = """const closed = [], on = {}, store = {}, none = { addListener() {} };
const event = n => ({ addListener: f => { on[n] = f; } });
globalThis.chrome = { runtime: { onMessage: none }, webNavigation: { onCreatedNavigationTarget: none },
  storage: { local: { get: async k => ({ [k]: store[k] }), set: async o => { Object.assign(store, o); } } },
  tabs: { onCreated: event("created"), onUpdated: event("updated"), remove: async id => { closed.push(id); } } };
""" + (links / name).read_text().replace('"use strict";', "") + """
(async () => { for (const [id, url] of TABS) { on.created({ id, url: "", pendingUrl: url }); on.updated(id, { url });
  await new Promise(r => setImmediate(r)); on.updated(id, { url }); await new Promise(r => setImmediate(r)); }
  console.log(JSON.stringify(closed)); })();""".replace("TABS", json.dumps(list(enumerate(tabs, 1))))
        out = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_the_first_welcome_only(self):
        for ext in (STABLE, BETA):
            page = f"chrome-extension://{ext}/app/app.html#/page/"
            self.assertEqual(self.closed("https://app.example/", page + "settings", page + "welcome?language=en",
                                         page + "welcome?language=en"), [3])

    def test_the_stable_ones_after_the_betas(self):
        page = "chrome-extension://%s/app/app.html#/page/welcome"
        self.assertEqual(self.closed(page % BETA, page % STABLE, page % STABLE, page % BETA), [1, 2])

    def test_no_other_extensions_or_sites(self):
        self.assertEqual(self.closed(f"chrome-extension://{'a' * 32}/app/app.html#/page/welcome",
                                     f"https://x.example/?chrome-extension://{STABLE}/app/app.html#/page/welcome"), [])

    def test_it_knows_the_same_extensions(self):
        text = "".join(p.read_text() for p in (HERE.parent / "webapp-links").glob("background-*.js"))
        self.assertEqual(set(re.findall(r"[a-p]{32}", text)), set(webapp_passwords.EXTENSIONS))


if __name__ == "__main__":
    unittest.main()

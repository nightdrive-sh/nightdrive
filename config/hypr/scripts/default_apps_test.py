#!/usr/bin/env python3
"""default-apps (#3273): a file opens in the same app whichever way it is opened. `.github/ci/check.py --test config/hypr/scripts/default_apps_test.py`.

Under Hyprland xdg-open knows no desktop: it reads a file's type with xdg-mime (mimetype, from perl-File-MimeInfo) and
its app from mimeapps.list, while Files and gio open ask GIO. Nothing is opened here: the types and apps are only
asked for, in a throwaway home."""

import os
import shutil
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
loader = SourceFileLoader("default_apps", str(HERE / "default-apps"))
da = module_from_spec(spec_from_loader("default_apps", loader))
loader.exec_module(da)

SAMPLES = {"notes.md": "# Notes\n", "table.csv": "a,b\n1,2\n", "data.json": '{"a": 1}\n'}
TOOLS = ("xdg-mime", "mimetype", "gio")


@unittest.skipUnless(all(shutil.which(t) for t in TOOLS), "needs xdg-utils, perl-File-MimeInfo and gio")
class SameType(unittest.TestCase):
    """xdg-open's type (xdg-mime query filetype, as its generic path asks) is GIO's, read from the name: without
    mimetype it asked file(1), which calls a .md or .csv text/plain."""

    def test_types(self):
        with tempfile.TemporaryDirectory() as d:
            # No desktop: xdg-mime's generic path, as under Hyprland
            env = {k: v for k, v in os.environ.items() if k not in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION",
                                                                     "KDE_FULL_SESSION", "GNOME_DESKTOP_SESSION_ID")}
            for name, text in SAMPLES.items():
                path = Path(d) / name
                path.write_text(text)
                xdg = subprocess.run(["xdg-mime", "query", "filetype", str(path)], capture_output=True, text=True,
                                     env=env).stdout.strip().split(";")[0]
                gio = subprocess.run(["gio", "info", "-a", "standard::content-type", str(path)], capture_output=True,
                                     text=True, env=env).stdout.split("standard::content-type:")[-1].strip()
                self.assertEqual(xdg, gio, name)
                self.assertNotEqual(xdg, "text/plain", name)


class Follow(unittest.TestCase):
    """Source code types with no app of their own get text/plain's app written down, so xdg-open's lookup (the type's
    own line in mimeapps.list) finds what GIO finds through the parents; a choice of the user's stays."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.mimeapps = os.path.join(self.dir.name, "mimeapps.list")
        self.followed = os.path.join(self.dir.name, "state", "code-follows-text")
        self.patches = [mock.patch.object(da, "MIMEAPPS", self.mimeapps),
                        mock.patch.object(da, "FOLLOWED", self.followed),
                        mock.patch.object(da, "CODE", ["application/json", "text/x-python", "text/x-rust"])]
        for p in self.patches: p.start()
        self.gio = {}   # what GIO answers for a type with no line of its own

    def tearDown(self):
        for p in self.patches: p.stop()
        self.dir.cleanup()

    def current(self, mime):
        return da.defaults(da.read_mimeapps()).get(mime) or self.gio.get(mime, "")

    def follow(self):
        with mock.patch.object(da, "current", self.current):
            da.follow()
        return da.defaults(da.read_mimeapps())

    def test_written_and_moved(self):
        # json and python reach text/plain's app through their parents; rust has an app of its own
        self.gio = {"text/plain": "writer.desktop", "application/json": "writer.desktop",
                    "text/x-python": "writer.desktop", "text/x-rust": "rustide.desktop"}
        own = self.follow()
        self.assertEqual(own["application/json"], "writer.desktop")
        self.assertEqual(own["text/x-python"], "writer.desktop")
        self.assertNotIn("text/x-rust", own)
        self.assertIn("application/json=writer.desktop;", Path(self.mimeapps).read_text())   # Added Associations too
        # A text editor chosen: the types written for the old one follow it
        Path(self.mimeapps).write_text(Path(self.mimeapps).read_text().replace(
            "[Default Applications]\n", "[Default Applications]\ntext/plain=editor.desktop\n"))
        own = self.follow()
        self.assertEqual(own["application/json"], "editor.desktop")
        self.assertEqual(own["text/x-python"], "editor.desktop")
        self.assertNotIn("text/x-rust", own)

    def test_choice_kept(self):
        self.gio = {"text/plain": "writer.desktop", "application/json": "writer.desktop",
                    "text/x-python": "writer.desktop"}
        Path(self.mimeapps).write_text("[Default Applications]\napplication/json=code.desktop\n")
        own = self.follow()
        self.assertEqual(own["application/json"], "code.desktop")
        self.assertEqual(own["text/x-python"], "writer.desktop")

    def test_no_text_app(self):
        self.follow()
        self.assertFalse(os.path.exists(self.mimeapps))

    def set_text_if_unset(self):
        apps = {"nightdrive-text.desktop": {"Name": "Text"}, "writer.desktop": {"Name": "Writer"}}
        with mock.patch.object(da, "entries", lambda: apps), mock.patch.object(da, "current", self.current):
            da.set_default("text", "nightdrive-text.desktop", if_unset=True)
        return da.defaults(da.read_mimeapps())

    def test_text_editor_installed(self):
        # #3414: nothing chosen, text/plain fell to the last app registering it (Writer), and the code types followed it
        self.gio = {"text/plain": "writer.desktop", "application/json": "writer.desktop"}
        self.follow()
        own = self.set_text_if_unset()
        for t in ("text/plain", "text/csv", "application/json"):
            self.assertEqual(own[t], "nightdrive-text.desktop", t)

    def test_text_editor_chosen_stays(self):
        # A text editor the user chose (Settings › Apps › Default apps) is left alone by an install or an update
        Path(self.mimeapps).write_text("[Default Applications]\ntext/plain=writer.desktop\n")
        own = self.set_text_if_unset()
        self.assertEqual(own["text/plain"], "writer.desktop")
        self.assertNotIn("text/csv", own)


class PdfFollowsBrowser(unittest.TestCase):
    """#5444: with no PDF app chosen, PDFs open in the browser chosen in Default apps. Unchosen, the type fell to
    sync-apps' hidden Chromium copy (~/.local/share/applications' mimeinfo.cache), Mail's PDFs to Chromium beside Brave."""

    APPS = {"brave-browser.desktop": {"Name": "Brave", "Exec": "/usr/bin/brave-browser %U", "Categories": "Network;WebBrowser;",
                                      "MimeType": "text/html;application/pdf;x-scheme-handler/https;"},
            "chromium-browser.desktop": {"Name": "Chromium", "Exec": "/usr/bin/chromium-browser %U",
                                         "Categories": "Network;WebBrowser;", "MimeType": "text/html;application/pdf;"},
            "firefox.desktop": {"Name": "Firefox", "Exec": "firefox %u", "Categories": "Network;WebBrowser;",
                                "MimeType": "text/html;application/pdf;"},
            "lynx.desktop": {"Name": "Lynx", "Exec": "lynx %u", "Categories": "Network;WebBrowser;", "MimeType": "text/html;"},
            "evince.desktop": {"Name": "Evince", "Exec": "evince %U", "Categories": "Office;Viewer;",
                               "MimeType": "application/pdf;"}}

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.mimeapps = os.path.join(d, "mimeapps.list")
        self.gio = {"application/pdf": "chromium-browser.desktop"}   # what the caches give an unchosen type
        self.patches = [mock.patch.object(da, "MIMEAPPS", self.mimeapps),
                        mock.patch.object(da, "PDF_FOLLOWED", os.path.join(d, "state", "pdf-follows-browser")),
                        mock.patch.object(da, "FOLLOWED", os.path.join(d, "state", "code-follows-text")),
                        mock.patch.dict(os.environ, {"XDG_DATA_HOME": os.path.join(d, "data")}),
                        mock.patch.object(da, "entries", lambda: dict(self.APPS)),
                        mock.patch.object(da, "current", self.current)]
        for p in self.patches: p.start()

    def tearDown(self):
        for p in self.patches: p.stop()
        self.dir.cleanup()

    def current(self, mime):
        return da.unwrap(da.defaults(da.read_mimeapps()).get(mime, "").split(";")[0]) or self.gio.get(mime, "")

    def set(self, kind, app):
        da.set_default(kind, app)
        return da.defaults(da.read_mimeapps())

    def test_follows_browser(self):
        own = self.set("browser", "brave-browser.desktop")
        self.assertEqual(own["application/pdf"], "nightdrive-newwindow-brave-browser.desktop")   # its new-window entry
        self.assertEqual(self.current("application/pdf"), "brave-browser.desktop")
        own = self.set("browser", "firefox.desktop")   # moved along with the next browser
        self.assertEqual(own["application/pdf"], "firefox.desktop")
        da.refresh_browser()   # every update: nothing changes
        self.assertEqual(da.defaults(da.read_mimeapps())["application/pdf"], "firefox.desktop")

    def test_chosen_pdf_app_stays(self):
        self.set("browser", "brave-browser.desktop")
        self.set("pdf", "evince.desktop")
        own = self.set("browser", "firefox.desktop")
        self.assertEqual(own["application/pdf"], "evince.desktop")
        # Chosen before Nightdrive followed anything: left alone too
        Path(self.mimeapps).write_text("[Default Applications]\napplication/pdf=chromium-browser.desktop\n")
        self.assertFalse(os.path.exists(da.PDF_FOLLOWED))   # set pdf forgot what was followed
        own = self.set("browser", "brave-browser.desktop")
        self.assertEqual(own["application/pdf"], "chromium-browser.desktop")

    def test_installed_reader_stays(self):
        self.gio = {"application/pdf": "evince.desktop"}   # unchosen, but a reader registered the type
        own = self.set("browser", "brave-browser.desktop")
        self.assertNotIn("application/pdf", own)

    def test_browser_without_pdf(self):
        own = self.set("browser", "lynx.desktop")
        self.assertNotIn("application/pdf", own)


class ViewerTakesPdf(PdfFollowsBrowser):
    """#5446: Viewer's install (set pdf --if-unset) takes PDFs from the browser follow_pdf() wrote, not from an app the
    user chose; its uninstall (forget) gives them back to the browser."""

    APPS = dict(PdfFollowsBrowser.APPS, **{
        "nightdrive-viewer.desktop": {"Name": "Viewer", "Exec": "viewer %f", "Categories": "Office;Viewer;",
                                      "MimeType": "application/pdf;"}})

    def test_takes_followed_browser(self):
        self.set("browser", "brave-browser.desktop")
        da.set_default("pdf", "nightdrive-viewer.desktop", if_unset=True)
        own = da.defaults(da.read_mimeapps())
        self.assertEqual(own["application/pdf"], "nightdrive-viewer.desktop")
        own = self.set("browser", "firefox.desktop")   # a new browser doesn't take it back
        self.assertEqual(own["application/pdf"], "nightdrive-viewer.desktop")

    def test_takes_unchosen(self):
        da.set_default("pdf", "nightdrive-viewer.desktop", if_unset=True)
        self.assertEqual(da.defaults(da.read_mimeapps())["application/pdf"], "nightdrive-viewer.desktop")

    def test_chosen_app_stays(self):
        self.set("browser", "brave-browser.desktop")
        self.set("pdf", "evince.desktop")
        da.set_default("pdf", "nightdrive-viewer.desktop", if_unset=True)
        self.assertEqual(da.defaults(da.read_mimeapps())["application/pdf"], "evince.desktop")
        # The browser chosen as the PDF app by hand is a choice too
        self.set("pdf", "brave-browser.desktop")
        da.set_default("pdf", "nightdrive-viewer.desktop", if_unset=True)
        self.assertEqual(da.defaults(da.read_mimeapps())["application/pdf"], "brave-browser.desktop")

    def test_forget_gives_back_to_browser(self):
        self.set("browser", "brave-browser.desktop")
        da.set_default("pdf", "nightdrive-viewer.desktop", if_unset=True)
        da.forget("pdf", "nightdrive-viewer.desktop")
        lines = da.read_mimeapps()
        self.assertEqual(da.defaults(lines)["application/pdf"], "nightdrive-newwindow-brave-browser.desktop")
        self.assertNotIn("nightdrive-viewer.desktop", "\n".join(lines))
        # Another app's choice isn't Viewer's to forget
        self.set("pdf", "evince.desktop")
        da.forget("pdf", "nightdrive-viewer.desktop")
        self.assertEqual(da.defaults(da.read_mimeapps())["application/pdf"], "evince.desktop")


if __name__ == "__main__":
    unittest.main()

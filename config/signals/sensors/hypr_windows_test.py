#!/usr/bin/env python3
"""Windows and apps as signals (sensors/hypr_windows.py, hypr_apps.py, Dashboard #3766): what each socket2 line
sends, without Hyprland. What is open at the start sends no event, an app opens with its first window and closes with
its last, a private window's title never goes, and a busy title doesn't fill the bus."""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import hypr_apps, hypr_windows  # noqa: E402


class WindowsTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.t = [], 100.0
        self.w = hypr_windows.Windows(lambda t, d, k="event": self.sent.append((t, d, k)),
                                      lambda c: {"org.mozilla.firefox": "Firefox"}.get(c, c),
                                      lambda c, t: c == "1password" or "Private Browsing" in t, lambda: self.t)
        clients = [{"address": "0xa1", "class": "kitty", "title": "~", "workspace": {"name": "1"}}]
        self.w.start(clients, "0xa1", "1", "DP-1")

    def topics(self):
        return [s[0] for s in self.sent]

    def feed(self, *lines):
        self.sent.clear()
        for raw in lines:
            self.w.line(raw)

    def test_start_sends_states_only(self):
        self.assertEqual(self.sent, [
            ("window.focused", {"app": "kitty", "class": "kitty", "title": "~", "workspace": "1"}, "state"),
            ("workspace.changed", {"workspace": "1", "monitor": "DP-1"}, "state")])

    def test_app_opens_with_its_first_window_and_closes_with_its_last(self):
        self.feed("openwindow>>b1,2,org.mozilla.firefox,Mozilla Firefox", "openwindow>>b2,2,org.mozilla.firefox,")
        self.assertEqual(self.topics(), ["window.opened", "app.opened", "window.opened"])
        self.assertEqual(self.sent[0][1], {"app": "Firefox", "class": "org.mozilla.firefox", "title": "Mozilla Firefox",
                                           "workspace": "2", "address": "b1"})
        self.assertEqual(self.sent[1][1], {"app": "Firefox", "class": "org.mozilla.firefox"})
        self.feed("closewindow>>b1")
        self.assertEqual(self.topics(), ["window.closed"])
        self.feed("closewindow>>b2")
        self.assertEqual(self.topics(), ["window.closed", "app.closed"])

    def test_already_open_app_doesnt_open_again(self):
        self.feed("openwindow>>b1,1,kitty,zsh")
        self.assertEqual(self.topics(), ["window.opened"])

    def test_title_with_commas(self):
        self.feed("openwindow>>b1,1,org.gnome.Nautilus,a, b, c")
        self.assertEqual(self.sent[0][1]["title"], "a, b, c")

    def test_private_title_never_sent(self):
        self.feed("openwindow>>c1,1,1password,Vault: bank", "activewindowv2>>c1", "closewindow>>c1")
        titles = [d.get("title") for _, d, _ in self.sent if "title" in d]
        self.assertTrue(titles and all(t == "" for t in titles), self.sent)
        self.feed("openwindow>>c2,1,firefox,x", "windowtitlev2>>c2,Bank — Private Browsing", "activewindowv2>>c2")
        self.assertEqual(self.sent[-1][1]["title"], "")

    def test_focus_and_unknown_or_none(self):
        self.feed("openwindow>>b1,3,org.mozilla.firefox,x", "activewindowv2>>b1")
        self.assertEqual(self.sent[-1], ("window.focused", {"app": "Firefox", "class": "org.mozilla.firefox",
                                                            "title": "x", "workspace": "3"}, "state"))
        self.feed("activewindowv2>>,")
        self.assertEqual(self.sent, [("window.focused", {}, "state")])
        self.feed("activewindowv2>>,")
        self.assertEqual(self.sent, [])

    def test_closing_the_focused_window_clears_focus(self):
        self.feed("closewindow>>a1")
        self.assertEqual(self.topics(), ["window.closed", "app.closed", "window.focused"])
        self.assertEqual(self.sent[-1][1], {})

    def test_busy_title_passes_once_per_period_and_its_last_comes(self):
        self.feed("windowtitlev2>>a1,build 1%")
        self.assertEqual(self.sent[-1][1]["title"], "build 1%")
        self.feed("windowtitlev2>>a1,build 2%", "windowtitlev2>>a1,build 3%")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.w.due(), 102.0)
        self.t = 102.5
        self.w.tick()
        self.assertEqual(self.sent, [("window.focused", {"app": "kitty", "class": "kitty", "title": "build 3%",
                                                         "workspace": "1"}, "state")])
        self.assertIsNone(self.w.due())

    def test_spinner_only_change_ignored(self):
        self.feed("windowtitlev2>>a1,◐ claude", "windowtitlev2>>a1,◑ claude", "windowtitlev2>>a1,✳ claude")
        self.assertEqual([d["title"] for _, d, _ in self.sent], ["◐ claude"])
        self.assertIsNone(self.w.due())

    def test_spinner_with_hyprlands_activewindow_lines_ignored(self):
        # Hyprland follows a focused window's new title with activewindow and activewindowv2 (#3807: a Claude
        # session's spinner sent window.focused about once a second through them).
        def title(t):
            return [f"windowtitle>>a1", f"windowtitlev2>>a1,{t}", f"activewindow>>kitty,{t}", "activewindowv2>>a1"]
        self.feed(*title("◐ #3795 Signals: the bus"))
        self.assertEqual([d["title"] for _, d, _ in self.sent], ["◐ #3795 Signals: the bus"])
        for i, t in enumerate(["◑ #3795 Signals: the bus", "◒ #3795 Signals: the bus", "◓ #3795 Signals: the bus",
                               "✳ #3795 Signals: the bus", "◐ #3795 Signals: the bus"]):
            self.t = 101.0 + i
            self.feed(*title(t))
            self.assertEqual(self.sent, [], t)
            self.assertIsNone(self.w.due(), t)
        self.t = 110.0
        self.w.tick()
        self.assertEqual(self.sent, [])
        # A real change still goes, and the busy-title limit holds through activewindowv2 too.
        self.feed(*title("◑ #3795 Signals: done"))
        self.assertEqual([d["title"] for _, d, _ in self.sent], ["◑ #3795 Signals: done"])
        self.t = 110.5
        self.feed(*title("◒ #3795 Signals: done 2"))
        self.assertEqual(self.sent, [])
        self.assertEqual(self.w.due(), 112.0)
        self.feed(*title("◓ #3795 Signals: done"))
        self.t = 112.0
        self.w.tick()
        self.assertEqual(self.sent, [], "the held-back title differs from the sent one only in its spinner")

    def test_focus_to_another_window_goes_at_once(self):
        self.feed("openwindow>>b1,1,kitty,◐ b")
        self.feed("windowtitlev2>>a1,x", "activewindowv2>>b1")
        self.assertEqual([d["title"] for _, d, _ in self.sent], ["x", "◐ b"])

    def test_unfocused_title_sends_nothing(self):
        self.feed("openwindow>>b1,1,x,a")
        self.feed("windowtitlev2>>b1,b")
        self.assertEqual(self.sent, [])

    def test_move_fullscreen_urgent_workspace(self):
        self.feed("movewindowv2>>a1,4,4")
        self.assertEqual(self.sent[-1][1]["workspace"], "4")
        self.feed("fullscreen>>1", "fullscreen>>1", "fullscreen>>0")
        self.assertEqual([d["on"] for _, d, _ in self.sent], [True, False])
        self.feed("urgent>>a1", "urgent>>a1", "urgent>>ffff")
        self.assertEqual(self.topics(), ["window.urgent"])
        self.t += hypr_windows.URGENT_EVERY
        self.feed("urgent>>a1")
        self.assertEqual(self.topics(), ["window.urgent"])
        self.feed("workspacev2>>5,5", "workspacev2>>5,5", "focusedmon>>HDMI-A-1,7")
        self.assertEqual([d for _, d, _ in self.sent], [{"workspace": "5", "monitor": "DP-1"},
                                                         {"workspace": "7", "monitor": "HDMI-A-1"}])

    def test_unknown_events_and_closes_ignored(self):
        self.feed("monitoradded>>DP-2", "closewindow>>dead", "garbage")
        self.assertEqual(self.sent, [])


class AppsTest(unittest.TestCase):
    def test_private_follows_claude_write(self):
        tmp = tempfile.mkdtemp()
        settings = os.path.join(tmp, "claude-write.json")
        with open(settings, "w") as f:
            json.dump({"blocked": ["Signal"]}, f)
        p = hypr_apps.Private(settings=settings)
        self.assertIsNotNone(p.classes, "claude-write's BLOCKED_CLASSES and BLOCKED_TITLES are read")
        self.assertTrue(p("org.keepassxc.KeePassXC", "db"))
        self.assertTrue(p("firefox", "Bank — Mozilla Firefox Private Browsing"))
        self.assertTrue(p("signal", "chat"))
        self.assertFalse(p("firefox", "News"))

    def test_private_without_its_list_hides_every_title(self):
        p = hypr_apps.Private(write="/nonexistent")
        self.assertTrue(p("firefox", "News"))

    def test_app_names(self):
        tmp = tempfile.mkdtemp()
        for name, body in (("org.mozilla.firefox.desktop", "Name=Firefox\n"),
                           ("slack-web.desktop", "Name=Slack\nStartupWMClass=chrome-app.slack.com-Default\n"),
                           ("org.gnome.Nautilus.desktop", "Name=Files\n")):
            with open(os.path.join(tmp, name), "w") as f:
                f.write("[Desktop Entry]\nType=Application\n" + body)
        names = hypr_apps.AppNames([tmp])
        self.assertEqual(names("org.mozilla.firefox"), "Firefox")
        self.assertEqual(names("chrome-app.slack.com-Default"), "Slack")
        self.assertEqual(names("nautilus"), "Files")
        self.assertEqual(names("steam_app_1"), "steam_app_1")


if __name__ == "__main__":
    unittest.main()

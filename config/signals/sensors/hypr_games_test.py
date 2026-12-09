"""game.running from window events (#3772): told on a change only, after the burst settles; at the start only while a
game runs; nothing without the Games plugin or when hyprctl doesn't answer."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hypr_games  # noqa: E402

GAMES = [{"id": "steam:1145360", "name": "Hades", "source": "steam"},
         {"id": "steam:620", "name": "Portal 2", "source": "steam"}]


def win(cls, hist, addr="0x1"):
    return {"class": cls, "initialClass": cls, "focusHistoryID": hist, "pid": 0, "address": addr, "mapped": True}


class Games(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.sent = []
        self.windows = []
        self.on = True
        self.proc = tempfile.mkdtemp()      # an empty /proc: only classes tell
        self.g = hypr_games.Games(lambda t, d, k: self.sent.append((t, d, k)), lambda: self.windows,
                                  library=lambda: GAMES, enabled=lambda: self.on, now=lambda: self.t, proc=self.proc)

    def tearDown(self):
        os.rmdir(self.proc)

    def settle(self):
        self.t += hypr_games.SETTLE_S
        self.g.tick()

    def test_start_without_game_sends_nothing(self):
        self.g.start([win("firefox", 0)], "", "1", "DP-1")
        self.assertEqual(self.sent, [])

    def test_start_with_game_sends_it(self):
        self.g.start([win("steam_app_620", 0)], "", "1", "DP-1")
        self.assertEqual(self.sent, [("game.running", {"on": True, "game": "Portal 2", "id": "steam:620"}, "state")])

    def test_open_and_close(self):
        self.g.start([], "", "1", "DP-1")
        self.windows = [win("steam_app_1145360", 0)]
        self.g.line("openwindow>>1,1,steam_app_1145360,Hades")
        self.assertEqual(self.sent, [], "not before it settles")
        self.assertEqual(self.g.due(), hypr_games.SETTLE_S)
        self.settle()
        self.assertEqual(self.sent[-1][1], {"on": True, "game": "Hades", "id": "steam:1145360"})
        # another window of the same game: no change, nothing sent
        self.g.line("openwindow>>2,1,steam_app_1145360,Hades")
        self.settle()
        self.assertEqual(len(self.sent), 1)
        self.windows = []
        self.g.line("closewindow>>1")
        self.settle()
        self.assertEqual(self.sent[-1][1], {"on": False, "game": "", "id": ""})
        self.assertIsNone(self.g.due())

    def test_most_recent_of_two(self):
        self.g.start([], "", "1", "DP-1")
        self.windows = [win("steam_app_620", 1, "0x1"), win("steam_app_1145360", 0, "0x2")]
        self.g.line("openwindow>>2,1,steam_app_1145360,Hades")
        self.settle()
        self.assertEqual(self.sent[-1][1]["game"], "Hades")

    def test_other_events_ignored(self):
        self.g.start([], "", "1", "DP-1")
        self.g.line("activewindowv2>>1")
        self.assertIsNone(self.g.due())

    def test_without_the_plugin(self):
        self.on = False
        self.g.start([win("steam_app_620", 0)], "", "1", "DP-1")
        self.g.line("openwindow>>1,1,steam_app_620,Portal")
        self.assertIsNone(self.g.due())
        self.assertEqual(self.sent, [])

    def test_hyprctl_silent_changes_nothing(self):
        self.g.start([win("steam_app_620", 0)], "", "1", "DP-1")
        self.g.clients = lambda: None
        self.g.line("closewindow>>1")
        self.settle()
        self.assertEqual(len(self.sent), 1)

    def test_a_game_that_ended_while_hyprland_restarted_goes_off(self):
        """#4690: Hyprland's socket starts again with the game gone: off, not on until the next game."""
        self.g.start([win("steam_app_620", 0)], "", "1", "DP-1")
        self.windows = [win("firefox", 0)]
        self.g.start(self.windows, "", "1", "DP-1")
        self.assertEqual(len(self.sent), 1, "not before the windows are read again")
        self.assertEqual(self.g.due(), self.t)
        self.g.tick()
        self.assertEqual(self.sent[-1][1], {"on": False, "game": "", "id": ""})
        self.assertEqual(len(self.sent), 2)

    def test_hyprctl_not_answering_at_start_isnt_a_game_ending(self):
        """#4690's review: snapshot gives [] when hyprctl fails; the game still runs, so nothing is sent."""
        self.g.start([win("steam_app_620", 0)], "", "1", "DP-1")
        self.g.clients = lambda: None
        self.g.start([], "", "1", "DP-1")
        self.g.tick()
        self.assertEqual(len(self.sent), 1)
        self.g.clients = lambda: [win("steam_app_620", 0)]      # it answers at the next window event: still on
        self.g.line("openwindow>>2,1,firefox,x")
        self.settle()
        self.assertEqual(self.sent[-1][1]["on"], True)

    def test_a_restarted_sensor_reads_the_bus(self):
        """#4690: the bus holds on from the sensor's last run (off is sent), off or nothing, or doesn't answer (nothing
        sent: an off it never had would fire "when the game stops")."""
        for bus, sends in ((True, True), (False, False), (None, False)):
            sent = []
            g = hypr_games.Games(lambda t, d, k: sent.append(d), lambda: [win("firefox", 0)], library=lambda: GAMES,
                                 enabled=lambda: True, now=lambda: 0.0, proc=self.proc, on_bus=lambda: bus)
            g.start([win("firefox", 0)], "", "1", "DP-1")
            g.tick()
            self.assertEqual(sent, [{"on": False, "game": "", "id": ""}] if sends else [], bus)

    def test_plugins_file(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("ferry\ngames\n")
        try:
            self.assertTrue(hypr_games.games_on(f.name))
        finally:
            os.unlink(f.name)
        self.assertFalse(hypr_games.games_on("/nonexistent/plugins"))


if __name__ == "__main__":
    unittest.main()

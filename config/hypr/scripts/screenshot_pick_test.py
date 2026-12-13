#!/usr/bin/env python3
"""What screenshot-pick makes of a click or a drag (#5039): which windows are on the screens and in what order, the boxes
slurp gets for them, and the window, region or nothing its answer means. No slurp, no Hyprland."""
import importlib.machinery
import importlib.util
import os
import unittest

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshot-pick")
loader = importlib.machinery.SourceFileLoader("screenshot_pick", PATH)
pick = importlib.util.module_from_spec(importlib.util.spec_from_loader("screenshot_pick", loader))
loader.exec_module(pick)


def monitor(id=0, x=0, y=0, w=1500, h=1000, scale=1, transform=0, ws="1", drawer=""):
    return {"id": id, "name": f"M{id}", "x": x, "y": y, "width": w, "height": h, "scale": scale, "transform": transform,
            "activeWorkspace": {"name": ws}, "specialWorkspace": {"name": drawer}}


def client(x, y, w, h, ws="1", mon=0, **more):
    return {"mapped": True, "hidden": False, "visible": True, "at": [x, y], "size": [w, h], "workspace": {"name": ws},
            "floating": False, "monitor": mon, "pinned": False, "fullscreen": 0, **more}


def slurp_click(rects, x, y):
    """As slurp answers a still click: the smallest box under the pointer, or nothing."""
    hit = [b for b in pick.boxes(rects) if pick.at([b], x, y)]
    if not hit:
        return None
    b = min(hit, key=pick.area)
    return pick.picked(f"{b[0]} {b[1]} {b[2] - b[0]} {b[3] - b[1]}", rects)


class Windows(unittest.TestCase):
    def test_only_what_is_on_the_screens(self):
        got = pick.windows([client(0, 0, 10, 10), client(0, 0, 20, 20, ws="2"), client(0, 0, 30, 30, hidden=True),
                            client(0, 0, 40, 40, visible=False), client(0, 0, 50, 50, ws="special:drawer"),
                            client(0, 0, 60, 60, ws="2", pinned=True)], [monitor()])
        self.assertEqual(got, [(0, 0, 10, 10), (0, 0, 60, 60)])

    def test_each_display_shows_its_own_workspace(self):
        got = pick.windows([client(0, 0, 10, 10), client(1500, 0, 20, 20, ws="2", mon=1)],
                           [monitor(), monitor(1, x=1500, ws="2")])
        self.assertEqual(got, [(0, 0, 10, 10), (1500, 0, 1520, 20)])

    def test_floating_over_tiled_and_the_drawer_over_both(self):
        got = pick.windows([client(0, 0, 10, 10, ws="special:drawer"), client(0, 0, 20, 20, floating=True),
                            client(0, 0, 30, 30)], [monitor(drawer="special:drawer")])
        self.assertEqual([r[2] for r in got], [30, 20, 10])

    def test_only_what_is_allowed_shows_over_full_screen(self):
        for floating in (False, True):
            got = pick.windows([client(0, 0, 10, 10, floating=True, allowedOverFullscreen=False),
                                client(0, 0, 20, 20, floating=True, allowedOverFullscreen=True),
                                client(0, 0, 1500, 1000, floating=floating, fullscreen=2)], [monitor()])
            self.assertEqual([r[2] for r in got], [1500, 20])

    def test_cut_to_the_display(self):
        self.assertEqual(pick.windows([client(1400, 0, 400, 100)], [monitor()]), [(1400, 0, 1500, 100)])

    def test_a_scaled_and_turned_display(self):
        self.assertEqual(pick.display_rect(monitor(w=3024, h=1964, scale=2)), (0, 0, 1512, 982))
        self.assertEqual(pick.display_rect(monitor(x=5, w=1920, h=1080, transform=1)), (5, 0, 1085, 1920))


class Picked(unittest.TestCase):
    LOW = (0, 0, 500, 500)
    BIG = (300, 100, 1200, 900)     # over LOW, and bigger: slurp alone would take LOW under the pointer
    SMALL = (400, 200, 600, 400)    # over both

    def test_the_topmost_window_at_every_point(self):
        for rects in ([self.LOW, self.BIG, self.SMALL], [self.BIG, self.LOW, self.SMALL], [self.SMALL, self.LOW, self.BIG],
                      [self.LOW, self.SMALL, self.BIG]):
            for x in range(0, 1300, 50):
                for y in range(0, 1000, 50):
                    top = pick.at(rects, x, y)
                    self.assertEqual(slurp_click(rects, x, y), top and ("window", top), (rects, x, y))

    def test_a_drag_is_the_region(self):
        self.assertEqual(pick.picked("10 20 200 100", [self.LOW]), ("region", (10, 20, 210, 120)))
        self.assertEqual(pick.picked("10 20 200 1", [self.LOW]), ("region", (10, 20, 210, 21)))

    def test_a_click_that_moves_a_little_is_a_click(self):
        self.assertEqual(pick.picked("450 250 3 2", [self.LOW, self.BIG]), ("window", self.BIG))
        self.assertEqual(pick.picked("298 500 3 1", [self.BIG]), ("window", self.BIG))   # drifted off its left edge
        self.assertIsNone(pick.picked("1300 950 3 2", [self.LOW, self.BIG]))


if __name__ == "__main__":
    unittest.main()

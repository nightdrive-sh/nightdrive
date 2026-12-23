#!/usr/bin/env python3
"""Rows.js: where the timeline's photos go. In sight, under the pointer and a row down are looked up without going through
the library, so each is held against going through it. Run in node, as the QML engine would run it."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = """
// n photos over three years, newest first, of the shapes cameras make: some days have one, some dozens
function library(n) {
    const shapes = [[4000, 3000], [3000, 4000], [6000, 4000], [9000, 2000], [1000, 4000], [0, 0]], out = []
    let day = 0
    for (let i = 0; i < n; i++) {
        if (i % 41 > 22 || i % 7 === 0) day++
        const d = new Date(Date.UTC(2026, 11, 22) - day * 86400000).toISOString().slice(0, 10)
        const [w, h] = shapes[(i * 7 + (i >> 3)) % shapes.length]
        out.push({ file: i + ".jpg", taken: d + "T12:00:00", width: w, height: h })
    }
    return out
}
const photos = library(1200), list = prepare(photos), wrong = []
const say = (ok, ...what) => { if (!ok && wrong.length < 10) wrong.push(what.join(" ")) }
const each = f => { for (let s = 0; s < STEPS.length; s++) for (const w of [320, 700, 1100, 1900]) f(flow(list, w, s, w < 500), w, "step " + s + " width " + w + ":") }
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Rows(unittest.TestCase):
    def run_js(self, body):
        code = (HERE / "Rows.js").read_text().replace(".pragma library", "") + LIBRARY + body
        r = subprocess.run(["node", "-"], input=code + "\nconsole.log(JSON.stringify(wrong))", capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_every_photo_once_within_the_page(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            say(lay.tiles.length === photos.length && lay.tiles.every((t, i) => t.p === photos[i]), at, "not every photo in its order")
            for (const [i, t] of lay.tiles.entries()) {
                say(t.w > 0 && t.h > 0 && t.x >= 0 && t.x + t.w <= w + 0.5 && t.y + t.h <= lay.height, at, "tile", i, "is off the page")
                const q = lay.tiles[i - 1]
                say(!q || t.y >= q.y + q.h || t.x >= q.x + q.w, at, "tile", i, "is over the one before")
            }
        })"""), [])

    def test_headings_count_the_photos(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            const by = lay.heads.filter(h => h.big !== lay.days)
            say(by.reduce((n, h) => n + h.count, 0) === photos.length, at, "the headings' counts")
            say(new Set(by.map(h => h.key)).size === by.length, at, "a day twice")
            say(lay.months.reduce((n, m) => n + m.count, 0) === photos.length, at, "the months' counts")
        })"""), [])

    def test_in_sight(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            for (let y = 0; y < lay.height; y += lay.height / 37) {
                const r = within(lay, y, y + 700)
                for (const [i, t] of lay.tiles.entries())
                    if (t.y < y + 700 && t.y + t.h > y) say(i >= r.first && i <= r.last, at, "tile", i, "isn't there at", y)
                for (const [i, h] of lay.heads.entries())
                    if (h.y < y + 700 && h.y + 20 > y) say(i >= r.firstHead && i <= r.lastHead, at, "heading", i, "isn't there at", y)
                // and not much more than that: the tiles are few
                const seen = lay.tiles.filter(t => t.y < y + 700 && t.y + t.h > y).length
                say(r.last - r.first + 1 <= seen + 120, at, r.last - r.first + 1, "tiles for the", seen, "in sight at", y)
            }
        })"""), [])

    def test_under_the_pointer(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            for (let i = 0; i < lay.tiles.length; i += 13) {
                const t = lay.tiles[i], x = t.x + t.w / 2, y = t.y + t.h / 2
                say(hit(lay, x, y) === i, at, "hit", i)
                say(near(lay, x, y, 40) === i, at, "near", i)
            }
            say(hit(lay, -5, 100) === -1, at, "outside")
        })"""), [])

    def test_a_row_up_and_down(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            for (let i = 0; i < lay.tiles.length; i += 7) {
                const t = lay.tiles[i], down = beside(lay, i, 1), up = beside(lay, i, -1)
                if (down !== i) say(lay.tiles[down].y >= t.y + t.h - 1, at, "down from", i)
                else say(!lay.tiles.some(q => q.y >= t.y + t.h), at, "no way down from", i)
                if (up !== i) say(lay.tiles[up].y + lay.tiles[up].h <= t.y + 1, at, "up from", i)
                else say(!lay.tiles.some(q => q.y + q.h <= t.y), at, "no way up from", i)
            }
        })"""), [])

    def test_smaller_steps_are_shorter_pages(self):
        self.assertEqual(self.run_js("""
        const high = STEPS.map((s, i) => flow(list, 1100, i, false).height)
        say(high.every((h, i) => !i || h > high[i - 1]), high)"""), [])

    def test_month(self):
        self.assertEqual(self.run_js("""
        each((lay, w, at) => {
            for (const [i, m] of lay.months.entries()) {
                const got = lay.months[monthAt(lay, m.y)]
                say(got.y === m.y, at, "month", m.key)
                say(m.p.taken.startsWith(m.key), at, "the picture of", m.key)
            }
            say(monthAt(lay, -1) === 0 && lay.months[monthAt(lay, 1e9)].y === lay.months[lay.months.length - 1].y, at, "the ends")
        })"""), [])

    def test_trash_goes_by_the_days_left(self):
        self.assertEqual(self.run_js("""
        const gone = prepare(photos.slice(0, 90).map((p, i) => Object.assign({ left: 30 - Math.floor(i / 10) }, p)))
        for (let s = 0; s < STEPS.length; s++) {
            const lay = flow(gone, 900, s, false)
            say(lay.heads.length === 9 && lay.heads.every((h, i) => h.key === "left:" + (30 - i) && h.count === 10), "step", s, JSON.stringify(lay.heads.slice(0, 2)))
            say(lay.months.length === 0 && lay.tiles.length === 90, "step", s, "has months")
        }"""), [])

    def test_empty(self):
        self.assertEqual(self.run_js("""
        const none = flow(prepare([]), 800, 4, false)
        say(none.tiles.length === 0 && none.height === 0, "not empty")
        say(within(none, 0, 500).last < within(none, 0, 500).first && hit(none, 5, 5) === -1 && monthAt(none, 0) === -1, "found something")"""), [])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""What is written of a favourite in Maps outlives its window (#5932), and the map's page a reload of the app's files, which
crashed it: `.github/ci/check.py --test plugins/maps/app/draft_test.py`."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


class MapsDraft(draftapp.Editors, draftapp.Base):
    name = "maps"
    fields = '''
            function spot(): string { return JSON.stringify({ id: "", name: "Oulu", kind: "City", glyph: "map", lat: 65.0121, lng: 25.4651, address: [], zoom: 13.5, box: null }) }
            function type(text: string): void { panel.made().begin(JSON.parse(probe.spot()), { name: "My town", note: text, glyph: "star" }) }
            function read(): string { return JSON.stringify({ ready: place.live && favourites.loaded, open: win.editing,
                text: win.editing ? panel.item.said.note : "", more: win.editing ? panel.item.said.name : "", saved: favourites.list.map(f => f.name) }) }
            function blank(): void { panel.made().begin(JSON.parse(probe.spot())) }
            function save(): void { panel.item.answer() }
            function drop(): void { panel.item.cancel() }'''
    said = "My town"

    def make(self):
        self.plugin("maps")
        self.probe()

    def test_saved_is_off_the_disk_and_there_on_the_next_start(self):
        self.start()
        self.ipc("type", "to be saved")
        self.on_disk("to be saved")
        self.ipc("save")
        self.nothing_left()
        self.assertTrue(draftapp.until(lambda: self.read().get("saved") == ["My town"]), self.log())
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: self.read().get("saved") == ["My town"]), self.log())

    def test_opened_and_left_as_it_was_is_nothing_to_keep(self):
        self.start()
        self.ipc("blank")
        time.sleep(1.6)
        self.assertEqual(self.disk(), [])

    def test_reloaded_again_and_again(self):
        self.start()
        for _ in range(3):
            self.ipc("reload")
            time.sleep(1.5)
            self.assertIsNone(self.proc.poll(), "the map's page crashed it:\n" + self.log())


if __name__ == "__main__":
    unittest.main()

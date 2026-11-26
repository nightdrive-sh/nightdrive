#!/usr/bin/env python3
"""Tests for which printer is the default here (choose.py): the Wi-Fi's own choice, a new router with the same SSID, a
new SSID, a cable, a printer replaced by another, and the memory file."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import choose  # noqa: E402

HP = {"name": "HP_LaserJet_M209dw_545CDE", "dnssd_name": "HP LaserJet M209dw (545CDE)",
      "uuid": "38ab34da-e4b1-4b3e-a19b-944a0e0e2e5d", "state": "idle"}
BROTHER = {"name": "Brother_HL_L2350DW", "dnssd_name": "Brother HL-L2350DW",
           "uuid": "e3248000-80ce-11db-8000-3c2af4a1b2c3", "state": "idle"}
CANON = {"name": "Canon_G3560", "dnssd_name": "Canon G3560", "uuid": None, "state": "unreachable"}


def chosen(ssid, printers, memory):
    p, why = choose.choose(ssid, printers, memory)
    return (p["name"] if p else None), why


class Choose(unittest.TestCase):
    def setUp(self):
        # HP chosen at work, then the Brother at home: the Brother is the most recent
        m = choose.load("/nonexistent")
        m = choose.remember(m, "Work", HP)
        self.memory = choose.remember(m, "Home", BROTHER)

    def test_the_wifis_own_choice_beats_the_most_recent(self):
        self.assertEqual(chosen("Work", [BROTHER, HP], self.memory), (HP["name"], "network"))
        self.assertEqual(chosen("Home", [BROTHER, HP], self.memory), (BROTHER["name"], "network"))

    def test_new_router_same_ssid(self):
        # A new router hands out new addresses: the printer is known by its UUID and name, the network by its SSID
        moved = dict(HP, uri="ipps://192.168.50.7/ipp/print")
        self.assertEqual(chosen("Work", [moved, BROTHER], self.memory), (HP["name"], "network"))

    def test_new_ssid_takes_the_most_recent_here(self):
        self.assertEqual(chosen("Cafe", [HP, BROTHER], self.memory), (BROTHER["name"], "recent"))
        self.assertEqual(chosen("Cafe", [HP, CANON], self.memory), (HP["name"], "recent"))

    def test_cable_takes_only_the_most_recent(self):
        # "Wired connection 1" is the same at work and at home: no SSID, so no network's own choice
        self.assertEqual(chosen(None, [HP, BROTHER], self.memory), (BROTHER["name"], "recent"))
        self.assertEqual(chosen(None, [HP], self.memory), (HP["name"], "recent"))

    def test_the_only_printer_here(self):
        self.assertEqual(chosen("Library", [CANON], self.memory), (CANON["name"], "only"))

    def test_several_unknown_printers_choose_none(self):
        other = dict(CANON, name="Epson_ET_2850", dnssd_name="EPSON ET-2850")
        self.assertEqual(chosen("Library", [CANON, other], self.memory), (None, None))
        self.assertEqual(chosen("Work", [], self.memory), (None, None))

    def test_printer_replaced(self):
        # Work's HP gave way to a new one of the same model, which announces the old name with a UUID of its own:
        # it isn't the remembered printer, and as the only one here it is the default until someone chooses
        new_hp = dict(HP, uuid="0b6e0c2a-0000-4000-8000-000000000001")
        self.assertEqual(chosen("Work", [new_hp], self.memory), (HP["name"], "only"))
        self.assertEqual(chosen("Work", [new_hp, CANON], self.memory), (None, None))
        m = choose.remember(self.memory, "Work", new_hp)
        self.assertEqual(chosen("Work", [new_hp, CANON], m), (HP["name"], "network"))
        self.assertEqual(m["networks"]["Work"]["uuid"], new_hp["uuid"])

    def test_without_uuid_the_mdns_name_then_the_queue(self):
        m = choose.remember(choose.load("/nonexistent"), "Home", CANON)
        renamed_queue = dict(CANON, name="Canon_G3560_2")
        self.assertEqual(chosen("Home", [renamed_queue, HP], m), ("Canon_G3560_2", "network"))
        usb = {"name": "Canon_USB", "dnssd_name": None, "uuid": None}
        m = choose.remember(m, "Home", usb)
        self.assertEqual(chosen("Home", [usb, HP], m), ("Canon_USB", "network"))

    def test_remember_keeps_one_of_each_latest_first(self):
        m = choose.remember(self.memory, None, HP)
        self.assertEqual([p["name"] for p in m["recent"]], [HP["name"], BROTHER["name"]])
        self.assertEqual(set(m["networks"]), {"Work", "Home"})  # a cable adds no network
        for i in range(20):
            m = choose.remember(m, None, dict(CANON, name=f"P{i}", dnssd_name=f"P {i}"))
        self.assertEqual(len(m["recent"]), choose.RECENT)
        self.assertEqual(m["recent"][0]["name"], "P19")

    def test_memory_file(self):
        d = tempfile.mkdtemp(prefix="choose-test-")
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "nightdrive", "printers.json")
        choose.save(self.memory, path)
        self.assertEqual(choose.load(path), self.memory)
        with open(path, "w") as f:
            f.write("{broken")
        self.assertEqual(choose.load(path), {"networks": {}, "recent": []})
        with open(path, "w") as f:
            f.write('{"networks": [], "recent": {"x": 1}}')
        self.assertEqual(choose.load(path), {"networks": {}, "recent": []})

    def test_memory_path_follows_xdg_state_home(self):
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": "/s"}):
            self.assertEqual(choose.memory_path(), "/s/nightdrive/printers.json")


if __name__ == "__main__":
    unittest.main()

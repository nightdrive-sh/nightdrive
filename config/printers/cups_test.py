#!/usr/bin/env python3
"""Tests for reading CUPS (cups.py) against fake lpstat and ipptool (fakecups.py): the printers here, their state,
supplies and names, an unreachable one, finding one by what people call it, and the jobs."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cups  # noqa: E402
import fakecups  # noqa: E402
from fakecups import BROTHER, BROTHER_URI, HP, HP_IPP, HP_URI, HP_UUID  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.fake.answer("lpstat", "no system default destination\n", when=["-d"])
        self.fake.network((HP, HP_URI), (BROTHER, BROTHER_URI))

    def tearDown(self):
        self.fake.close()


class Printers(Base):
    def test_the_hp_as_it_says(self):
        hp = cups.printers()[0]
        self.assertEqual(hp["name"], HP)
        self.assertEqual(hp["dnssd_name"], "HP LaserJet M209dw (545CDE)")
        self.assertEqual(hp["uuid"], HP_UUID)  # without urn:uuid:
        self.assertEqual(hp["state"], "idle")
        self.assertEqual(hp["reasons"], [{"reason": "toner-low", "severity": "warning", "text": "Toner low"}])
        self.assertEqual(hp["supplies"], [{"name": "Black Cartridge HP W1350A", "type": "toner",
                                           "color": "#000000", "level": 0, "low": True}])
        self.assertIs(hp["duplex"], True)
        self.assertIs(hp["color"], False)
        self.assertIsNone(hp["message"])  # an empty message is none
        self.assertIs(hp["default"], False)

    def test_unreachable_keeps_its_name_from_the_uri(self):
        # A printer lpstat still lists but which doesn't answer (asleep, just left the network)
        br = cups.printers()[1]
        self.assertEqual(br["state"], "unreachable")
        self.assertEqual(br["dnssd_name"], "Brother HL-L2350DW")
        self.assertIsNone(br["uuid"])
        self.assertEqual(br["supplies"], [])
        self.assertIsNone(br["duplex"])

    def test_default(self):
        self.fake.answer("lpstat", f"system default destination: {HP}\n", when=["-d"])
        self.assertEqual(cups.default_name(), HP)
        self.assertEqual([p["default"] for p in cups.printers()], [True, False])

    def test_none_here(self):
        self.fake.answer("lpstat", "", when=["-l", "-e"])
        self.assertEqual(cups.printers(), [])

    def test_cups_not_running_is_an_error(self):
        self.fake.answer("lpstat", when=["-l", "-e"], rc=1, err="lpstat: Bad file descriptor\n")
        with self.assertRaisesRegex(cups.CupsError, "Bad file descriptor"):
            cups.printers()

    def test_permanent_queue_line(self):
        self.fake.answer("lpstat", "Office permanent ipp://10.0.0.5/ipp/print ipp://10.0.0.5/ipp/print\n"
                                   "Lonely\n", when=["-l", "-e"])
        self.assertEqual(cups.destinations(), [{"name": "Office", "uri": "ipp://10.0.0.5/ipp/print"},
                                               {"name": "Lonely", "uri": None}])
        self.assertIsNone(cups.dnssd_name("ipp://10.0.0.5/ipp/print"))

    def test_dnssd_uri_is_asked_over_ipp(self):
        # CUPS 2.4.20 lists an mDNS printer as dnssd://, which ipptool refuses: the printer must be asked at the
        # same service name under ipp:// (#4926), or it always looks unreachable
        dnssd = "dnssd://HP%20LaserJet%20M209dw%20(545CDE)._ipp._tcp.local/?uuid=" + HP_UUID
        asked = "ipp://HP%20LaserJet%20M209dw%20(545CDE)._ipp._tcp.local/"
        self.fake.answer("lpstat", f"{HP} network none {dnssd}\n", when=["-l", "-e"])
        self.fake.answer("ipptool", HP_IPP, when=[asked, "printer.test"])
        hp = cups.printers()[0]
        self.assertEqual(hp["state"], "idle")
        self.assertEqual(hp["uri"], dnssd)  # what CUPS calls it stays

    def test_ipp_uri(self):
        self.assertEqual(cups.ipp_uri("dnssd://A%20B._ipps._tcp.local/?uuid=1"), "ipps://A%20B._ipps._tcp.local/")
        self.assertEqual(cups.ipp_uri("ipp://10.0.0.5/ipp/print"), "ipp://10.0.0.5/ipp/print")
        self.assertIsNone(cups.ipp_uri("dnssd://A._printer._tcp.local/"))  # LPD: no IPP to ask
        self.assertIsNone(cups.ipp_uri(None))


class Values(unittest.TestCase):
    def test_reasons(self):
        got = cups.reasons(["media-empty-error", "offline-report", "none", "media-jam", "com.example-thing-warning"])
        self.assertEqual([(r["reason"], r["severity"], r["text"]) for r in got], [
            ("media-empty", "error", "Out of paper"), ("offline", "report", "Offline"),
            ("media-jam", "error", "Paper jam"),  # no suffix: an error
            ("com.example-thing", "warning", "Com.example thing")])
        self.assertEqual(cups.reasons("none"), [])

    def test_colour_supplies(self):
        got = cups.supplies({"marker-names": ["Cyan", "Black", "Waste"], "marker-levels": [55, 4, -3],
                             "marker-low-levels": [10, 10, 10], "marker-high-levels": [100, 100, 100],
                             "marker-types": ["ink-cartridge", "ink-cartridge", "waste-ink"]})
        self.assertEqual([(s["name"], s["level"], s["low"]) for s in got],
                         [("Cyan", 55, False), ("Black", 4, True), ("Waste", None, False)])

    def test_level_scaled_to_high(self):
        got = cups.supplies({"marker-names": "Toner", "marker-levels": 25, "marker-high-levels": 50})
        self.assertEqual(got[0]["level"], 50)


class Find(Base):
    def test_by_queue_mdns_name_and_uuid(self):
        self.assertEqual(cups.find(HP), HP)
        self.assertEqual(cups.find("hp laserjet m209dw (545cde)"), HP)
        self.assertEqual(cups.find("urn:uuid:" + HP_UUID.upper()), HP)
        self.assertEqual(cups.find("brother hl-l2350dw"), BROTHER)

    def test_mdns_name_once_cups_made_the_queue(self):
        # With its queue made (it is the default, or printed to), lpstat gives the printer's address, not its name
        self.fake.answer("lpstat", f"{HP} network none ipps://NPI545CDE.local:631/ipp/print\n", when=["-l", "-e"])
        self.fake.answer("ipptool", fakecups.HP_IPP, when=["NPI545CDE", "printer.test"])
        self.assertEqual(cups.find("HP LaserJet M209dw (545CDE)"), HP)

    def test_queue_name_without_asking_the_printers(self):
        cups.find(HP)
        self.assertEqual(self.fake.calls("ipptool"), [])

    def test_unknown_names_the_ones_here(self):
        with self.assertRaisesRegex(cups.CupsError, f"No printer 'Canon' here.*{HP}, {BROTHER}"):
            cups.find("Canon")


class Jobs(Base):
    def test_jobs(self):
        self.fake.answer("ipptool", [
            {"group-tag": "operation-attributes-tag"},
            {"group-tag": "job-attributes-tag", "job-id": 43, "job-name": "b.pdf", "job-state": 3,
             "job-state-reasons": "none", "job-printer-uri": f"ipp://localhost/printers/{HP}",
             "job-originating-user-name": "jari", "time-at-creation": 1764150000},
            {"group-tag": "job-attributes-tag", "job-id": 42, "job-name": "a.pdf", "job-state": 5,
             "job-state-reasons": ["job-printing"], "job-printer-uri": f"ipp://localhost/printers/{HP}",
             "job-impressions-completed": 2},
        ], when=["jobs.test", "which=not-completed"])
        got = cups.jobs()
        self.assertEqual([(j["id"], j["state"], j["printer"], j["title"]) for j in got],
                         [(42, "printing", HP, "a.pdf"), (43, "pending", HP, "b.pdf")])
        self.assertEqual(got[0]["reasons"], ["job-printing"])
        self.assertEqual(got[1]["reasons"], [])
        call = self.fake.calls("ipptool")[-1]
        self.assertIn(cups.CUPS_URI, call)
        self.assertIn("user=" + __import__("getpass").getuser(), call)

    def test_ipptools_broken_json_for_several_jobs(self):
        # #3697: two jobs or more came back as "CUPS didn't answer"
        self.fake.answer("ipptool", fakecups.JOBS_IPP_RAW, when=["jobs.test"])
        got = cups.jobs()
        self.assertEqual([(j["id"], j["state"], j["printer"], j["title"]) for j in got],
                         [(1, "pending", HP, "a.pdf"), (2, "held", HP, "b.pdf"), (3, "pending", HP, "c.pdf")])
        self.assertEqual(got[1]["reasons"], ["job-hold-until-specified"])
        self.assertEqual(got[2]["created"], 1795702737)

    def test_completed(self):
        self.fake.answer("ipptool", [{"group-tag": "operation-attributes-tag"}], when=["which=completed"])
        self.assertEqual(cups.jobs("completed"), [])

    def test_cups_down(self):
        self.fake.answer("ipptool", "", when=["jobs.test"], rc=1)
        self.fake.answer("lpstat", "scheduler is not running\n", when=["-r"])
        with self.assertRaisesRegex(cups.CupsError, "scheduler is not running"):
            cups.jobs()


class IpptoolJson(unittest.TestCase):
    def test_valid_json_as_such(self):
        text = '[{"group-tag": "printer-attributes-tag", "a": "x\\n  \\"b\\""}]'
        self.assertEqual(cups.parse_ipptool_json(text), [{"group-tag": "printer-attributes-tag", "a": 'x\n  "b"'}])

    def test_groups_run_together_after_any_value(self):
        # a group may end in a string, number, true/false, null or a list of several values
        for last in ('"x"', "7", "true", "false", "null", '["a", "b"]'):
            text = f'[\n  {{\n    "group-tag": "job-attributes-tag",\n    "k": {last}\n    "k": 1\n  }}\n]\n'
            self.assertEqual(cups.parse_ipptool_json(text),
                             [{"group-tag": "job-attributes-tag", "k": __import__("json").loads(last)},
                              {"group-tag": "job-attributes-tag", "k": 1}], last)

    def test_still_broken_raises(self):
        with self.assertRaises(ValueError):
            cups.parse_ipptool_json('[{"a": 1')


if __name__ == "__main__":
    unittest.main()

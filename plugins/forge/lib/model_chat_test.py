#!/usr/bin/env python3
"""Claude beside the models (#5403): its conversation has only its three tools, a proposal changes nothing, and the
user's accept changes the prints' choices alone, never the printer; files are added only as Claude saw them.
`.github/ci/check.py --test plugins/forge/lib/model_chat_test.py`."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import fake_octoprint as fake  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402

COMMAND = cli_test.COMMAND


class ModelChat(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        srv = fake.serve(0, shapes.KEY)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.machine = fake.Handler.printer
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
        os.mkdir(self.file("bin"))
        with open(self.file("bin/slicer"), "w", encoding="ascii") as f:
            f.write(cli_test.SLICER)
        os.chmod(self.file("bin/slicer"), 0o755)
        self.env.update(HOME=self.tmp.name, FORGE_PRUSA_SLICER=self.file("bin/slicer"), NIGHTDRIVE_CLAUDE="/bin/true",
                        FORGE_OCTOPRINT_URL="http://127.0.0.1:%d" % srv.server_address[1], FORGE_OCTOPRINT_KEY=shapes.KEY)
        threemf.write(self.file("hook.3mf"), shapes.box(30, 20, 10).on_bed(), [(0, 0)])
        shapes.write_stl(self.file("tall.stl"), shapes.box(10, 10, 60))
        self.hook = self.forge("add", self.file("hook.3mf"), "--json")["id"]
        self.tall = self.forge("add", self.file("tall.stl"), "--json")["id"]

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def forge(self, *args, stdin=None, chat=None, fails=False):
        env = dict(self.env, **({"NIGHTDRIVE_CHAT": chat} if chat else {}))
        r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, input=stdin or "", timeout=100)
        self.assertEqual(r.returncode != 0, fails, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fails else json.loads(r.stdout)

    def project(self, pid):
        with open(self.file("Prints/%s/project.json" % pid), encoding="utf-8") as f:
            return json.load(f)

    def propose(self, chat, **args):
        return self.forge("chat", "propose", stdin=json.dumps(args), chat=chat["key"])

    def test_only_its_own_tools(self):
        """No shell, files or web: the tools are named, and it gets nothing else (only_tools.py)"""
        chat = self.forge("chat", "open", "--json", self.hook)
        with mock.patch.dict(os.environ, self.env, clear=True):
            import model_chat
            argv = model_chat.argv(chat["id"], "say", ["--", "will PLA hold?"])
        self.assertEqual(argv[argv.index("--only-tools") + 1],
                         "forge_model_look,forge_model_picture,forge_model_propose,forge_model_split,forge_model_cut,forge_model_join,forge_material_propose")
        self.assertNotIn("--sandbox", argv)
        self.assertTrue(argv[argv.index("say") + 1].startswith("forge:"))      # cli.py refuses the printer's commands to it
        self.assertEqual(argv[-1], "will PLA hold?")
        with open(os.path.join(os.path.dirname(COMMAND), "..", "mcp.json"), encoding="utf-8") as f:
            tools = json.load(f)["tools"]
        # Its own are only proposals; the rest, Claude's anywhere else (#5527), read, change with an Undo, or act on
        # the printer only once the user allows it on screen (pause and resume, #5538), and never to it
        ours = [t for t in tools if t.get("env") == "NIGHTDRIVE_MCP_ONLY"]
        self.assertEqual({t["name"] for t in ours}, set(model_chat.TOOLS))
        self.assertTrue(all(t["class"] == "read" for t in ours))
        self.assertTrue(all(t["class"] == "read" or t.get("undo") for t in tools if t not in ours and t["class"] != "act"))
        self.assertEqual({t["name"] for t in tools if t["class"] == "act"}, {"forge_print_pause", "forge_print_resume"})

    def test_a_print_added_again_is_another_conversation(self):
        first = self.forge("chat", "open", "--json", self.hook, self.tall)
        self.assertEqual(self.forge("chat", "open", "--json", self.tall, self.hook)["id"], first["id"])
        self.forge("rename", self.hook, "Pipe hook", "--json")        # a rename keeps it
        self.assertEqual(self.forge("chat", "open", "--json", self.hook, self.tall)["id"], first["id"])
        self.forge("trash", self.hook, "--json")
        # The conversation goes on about what is left (#5490: a split puts the whole in the trash), told it is gone
        gone = lambda: [i["in_library"] for i in self.forge("chat", "look", stdin="{}", chat=first["key"])["items"]]  # noqa: E731
        self.assertEqual(sorted(gone()), [False, True])
        # In the same second too: the folder is another
        again = self.forge("add", self.file("hook.3mf"), "--name", "hook", "--json")
        self.assertEqual(again["id"], self.hook)
        self.assertEqual(sorted(gone()), [False, True])
        self.assertNotEqual(self.forge("chat", "open", "--json", self.hook, self.tall)["id"], first["id"])

    def test_tools_only_in_its_conversation(self):
        self.assertIn("only in a conversation", self.forge("chat", "look", stdin="{}", fails=True))
        self.assertIn("only in a conversation", self.forge("chat", "look", stdin="{}", chat="forge:/somewhere", fails=True))

    def test_a_proposal_changes_nothing(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        before = self.project(self.tall)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertEqual(look["items"][0]["name"], "tall")
        self.assertEqual({w["side"] for w in look["items"][0]["ways_down"]}, {"bottom", "top", "front", "back", "left", "right"})
        self.propose(chat, changes=[{"model": 1, "material": "petg", "infill": 30, "copies": 2}])
        self.assertEqual(self.project(self.tall), before)
        for wrong, said in (({"model": 1, "material": "wood"}, "material is one of"), ({"model": 1, "copies": 500}, "copies from 1"),
                            ({"model": 1, "infill": 120}, "infill is a percentage"), ({"model": 2, "infill": 20}, "model is the n"),
                            ({"model": 1, "material": "pla"}, "it is so already")):
            self.assertIn(said, self.forge("chat", "propose", stdin=json.dumps({"changes": [wrong]}), chat=chat["key"], fails=True))
        self.assertIn("together is for two", self.forge("chat", "propose", chat=chat["key"], fails=True, stdin=json.dumps(
            {"changes": [{"model": 1, "infill": 20}], "together": {"material": "pla"}})))
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)

    def test_accept_changes_its_choices_and_prints_nothing(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        before = self.project(self.tall)
        self.propose(chat, changes=[{"model": 1, "material": "petg", "infill": 30, "supports": "on", "copies": 3}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual(offer["items"][0]["was"]["material"], "pla")
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual(out["open"], self.tall)
        after = self.project(self.tall)
        self.assertEqual((after["material"], after["infill"], after["supports"], after["copies"]), ("petg", 30, "on", 3))
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {"material", "infill", "supports", "copies"})
        self.assertFalse(os.path.exists(self.file("Prints/%s/history.jsonl" % self.tall)))
        self.assertEqual(self.machine.files, {})                 # nothing reached the printer
        self.assertIn("isn't waiting", self.forge("chat", chat["id"], "accept", offer["id"], fails=True))
        # The page shows them, and slices with them
        shown = self.forge("slice", self.tall, "--json")
        self.assertEqual((shown["infill_now"], shown["supports"], shown["copies"]), (30, "on", 3))

    def test_the_side_down_and_a_plate(self):
        chat = self.forge("chat", "open", "--json", self.tall, self.hook)
        n = next(i["n"] for i in chat["items"] if i["name"] == "tall")
        self.propose(chat, changes=[{"model": n, "down": "bottom"}], together={"material": "petg"})
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual(self.project(self.tall)["size"][2], 60)         # standing, as its file has it
        plate = self.project(out["open"])
        self.assertEqual((plate["material"], len(plate["parts"])), ("petg", 2))
        self.assertEqual(self.machine.files, {})

    def test_a_replaced_or_dropped_one_is_not_made(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        first = self.propose(chat, changes=[{"model": 1, "infill": 40}])["proposal"]
        second = self.propose(chat, changes=[{"model": 1, "infill": 50}], replaces=first)["proposal"]
        self.assertIn("isn't waiting", self.forge("chat", chat["id"], "accept", first, fails=True))
        self.assertTrue(self.forge("chat", chat["id"], "drop", second)["dropped"])
        self.assertIn("isn't waiting", self.forge("chat", chat["id"], "accept", second, fails=True))
        self.assertIsNone(self.project(self.tall).get("infill"))

    def test_files_added_as_claude_saw_them(self):
        shapes.write_stl(self.file("new.stl"), shapes.box(20, 20, 20))
        chat = self.forge("chat", "open", "--json", "--file", self.file("new.stl"))
        self.assertEqual(chat["kind"], "files")
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertFalse(look["items"][0]["in_library"])
        self.assertFalse(os.path.exists(self.file("Prints/new")))           # studied, not added
        self.propose(chat, changes=[{"model": 1, "material": "petg", "infill": 25, "copies": 2}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        added = self.project(out["open"])
        self.assertEqual((added["material"], added["infill"], added["copies"]), ("petg", 25, 2))
        # One changed since Claude looked at it isn't added
        shapes.write_stl(self.file("other.stl"), shapes.box(15, 15, 15))
        chat = self.forge("chat", "open", "--json", "--file", self.file("other.stl"))
        self.propose(chat, changes=[{"model": 1, "infill": 20}])
        shapes.write_stl(self.file("other.stl"), shapes.box(16, 15, 15))
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertIn("changed since Claude", self.forge("chat", chat["id"], "accept", offer["id"], fails=True))
        self.assertFalse(os.path.exists(self.file("Prints/other")))
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)      # open again

    def test_what_an_accept_added_is_a_card(self):
        """#5469: the prints an accept added are a card in the conversation where they were proposed, by their id, and
        stay there (its session's file, read again by show); a change to prints already there is none"""
        import chat_fixture
        shapes.write_stl(self.file("clicker.stl"), shapes.box(20, 20, 8))
        chat = self.forge("chat", "open", "--json", "--file", self.file("clicker.stl"))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Add it"), ("assistant", "Proposed: PLA, 15 %.")])
        self.propose(chat, changes=[{"model": 1, "material": "pla"}])
        out = self.forge("chat", chat["id"], "accept", self.forge("chat", chat["id"], "offers")["offers"][0]["id"])
        thread = self.forge("chat", chat["id"], "show", "--json")["thread"]
        self.assertEqual(thread[-1]["from"], {"kind": "items", "items": [{"ref": out["open"], "title": "clicker"}]})
        # A change to a print in the library adds no card
        models = self.forge("chat", "open", "--json", self.hook)
        chat_fixture.said(self.tmp.name, models["key"], [("user", "PETG?"), ("assistant", "Yes.")])
        self.propose(models, changes=[{"model": 1, "material": "petg"}])
        self.forge("chat", models["id"], "accept", self.forge("chat", models["id"], "offers")["offers"][0]["id"])
        self.assertEqual([l["kind"] for l in self.forge("chat", models["id"], "show", "--json")["thread"]], ["text", "text"])

    def test_an_accept_that_failed_midway_still_tells_what_it_added(self):
        """Review (#5469): A added, then B changed since Claude looked: A's card at once, as the retry finds it in the
        library already (not new), and B's on the retry"""
        import chat_fixture
        shapes.write_stl(self.file("a.stl"), shapes.box(20, 20, 8))
        shapes.write_stl(self.file("b.stl"), shapes.box(15, 15, 8))
        chat = self.forge("chat", "open", "--json", "--file", self.file("a.stl"), self.file("b.stl"))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Add them"), ("assistant", "Proposed.")])
        self.propose(chat, changes=[{"model": 1, "material": "pla"}, {"model": 2, "material": "pla"}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        shapes.write_stl(self.file("b.stl"), shapes.box(16, 15, 8))
        self.assertIn("changed since Claude", self.forge("chat", chat["id"], "accept", offer, fails=True))
        shapes.write_stl(self.file("b.stl"), shapes.box(15, 15, 8))
        self.forge("chat", chat["id"], "accept", offer)
        thread = self.forge("chat", chat["id"], "show", "--json")["thread"]
        told = [i["title"] for l in thread if l["kind"] == "added" for i in l["from"]["items"]]
        self.assertEqual(sorted(told), ["a", "b"])

    def plate_copies(self, pid):
        with zipfile.ZipFile(self.file("Prints/%s/plate.3mf" % pid)) as z:
            return z.read("3D/3dmodel.model").decode().count("<item ")

    def test_a_side_that_fits_fewer_copies(self):
        """Review: a side down chosen with more copies than then fit left plate.3mf turned and project.json as it was"""
        shapes.write_stl(self.file("plate.stl"), shapes.box(5, 100, 100))
        pid = self.forge("add", self.file("plate.stl"), "--json")["id"]
        for side in ("left", "front", "bottom", "top", "back", "right", "auto"):
            most = self.project(pid)["max_copies"]
            shown = self.forge("slice", pid, "--copies", str(most), "--down", side, "--json")
            d = self.project(pid)
            self.assertEqual((shown["copies"], d["copies"], d["down"]), (min(most, d["max_copies"]), shown["copies"], None if side == "auto" else side))
            self.assertEqual(self.plate_copies(pid), d["copies"])

    @unittest.skipUnless(shutil.which("openscad"), "needs OpenSCAD")
    def test_a_templates_brim_stays(self):
        """Review: another way up made it printable again without the brim its template gives"""
        pid = self.forge("make", "cable-holder", "--json")["id"]
        brim = self.project(pid)["settings"].get("brim_width")
        self.assertTrue(brim)
        for side in ("left", "auto"):
            self.forge("slice", pid, "--down", side, "--json")
            self.assertEqual(self.project(pid)["settings"].get("brim_width"), brim)

    def test_a_file_in_the_library_already(self):
        """Review: its card said Add, and accept changed the print that is there"""
        chat = self.forge("chat", "open", "--json", "--file", self.file("tall.stl"))
        self.assertIn("it is so already", self.forge("chat", "propose", chat=chat["key"], fails=True,
                                                     stdin=json.dumps({"changes": [{"model": 1, "material": "pla"}]})))
        self.propose(chat, changes=[{"model": 1, "infill": 20}])
        item = self.forge("chat", chat["id"], "offers")["offers"][0]["items"][0]
        self.assertEqual((item["existing"], item["was"]["infill"], item["to"]), ("tall", None, {"infill": 20}))
        out = self.forge("chat", chat["id"], "accept", self.forge("chat", chat["id"], "offers")["offers"][0]["id"])
        self.assertIn("in the library already", out["notes"][0])
        self.assertEqual((out["prints"], self.project(self.tall)["infill"]), ([self.tall], 20))
        self.assertEqual(sorted(os.listdir(self.file("Prints"))), sorted([self.hook, self.tall]))

    def test_one_that_fails_partway_waits_again(self):
        chat = self.forge("chat", "open", "--json", self.hook, self.tall)
        n = {i["name"]: i["n"] for i in chat["items"]}
        self.propose(chat, changes=[{"model": n["hook"], "infill": 20}, {"model": n["tall"], "infill": 30}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        self.forge("trash", self.tall, "--json")
        self.assertIn("hook changed, then", self.forge("chat", chat["id"], "accept", offer, fails=True))
        self.assertEqual([o["id"] for o in self.forge("chat", chat["id"], "offers")["offers"]], [offer])

    def test_nothing_to_change(self):
        chat = self.forge("chat", "open", "--json", self.hook)
        for same in ({"supports": "auto"}, {"down": "auto"}, {"infill": "auto"}, {"copies": 1}):
            self.assertIn("it is so already", self.forge("chat", "propose", chat=chat["key"], fails=True,
                                                         stdin=json.dumps({"changes": [{"model": 1, **same}]})))

    def test_another_model_of_a_zip_has_forges_way_up(self):
        with zipfile.ZipFile(self.file("two.zip"), "w") as z:
            for name, box in (("a.stl", shapes.box(10, 20, 30)), ("b.stl", shapes.box(40, 10, 10))):
                shapes.write_stl(self.file(name), box)
                z.write(self.file(name), name)
        pid = self.forge("add", self.file("two.zip"), "--json")["id"]
        self.forge("slice", pid, "--down", "top", "--json")
        other = next(m for m in self.project(pid)["models"] if m != self.project(pid)["model"])
        self.forge("slice", pid, "--model=" + other, "--down", "top", "--json")
        self.assertEqual((self.project(pid)["model"], self.project(pid)["down"]), (other, None))

    def test_plus_from_a_labels_ranges(self):
        """"Make PLA+ settings, 230–250 °C, print speed 40–100 mm/s" (#5527): a new material from PLA, its values inside
        the ranges on the card before anything is kept, the top speed as the most flow; one press makes it"""
        chat = self.forge("chat", "open", "--json", self.hook)
        out = self.forge("chat", "material", chat=chat["key"], stdin=json.dumps({
            "action": "new", "name": "PLA+", "from": "pla", "settings": {"nozzle": 240, "max_volumetric_speed": 7.9},
            "why": "240 °C, the middle of 230–250; 100 mm/s at 0.2 mm layers is about 7.9 mm³/s"}))
        self.assertEqual(out["card"]["values"], ["Nozzle: 205 °C → 240 °C", "Nozzle, first layer: 210 °C → 245 °C",
                                                 "Most flow: 12 mm³/s → 7.9 mm³/s"])
        self.assertEqual({m["id"] for m in self.forge("material", "--json")}, {"pla", "petg"})     # nothing made yet
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["kind"], offer["action"], offer["from_name"]), ("material", "new", "PLA"))
        done = self.forge("chat", chat["id"], "accept", offer["id"])["material"]
        self.assertEqual((done["id"], done["name"]), ("pla-plus", "PLA+"))
        made = self.forge("material", "show", "pla-plus", "--json")
        self.assertEqual((made["base"], made["nozzle"]), ("pla", 240))
        self.assertTrue(230 <= made["nozzle"] <= 250)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertEqual(next(m for m in look["materials"] if m["id"] == "pla-plus")["made_from"], "pla")
        self.assertEqual(look["proposals"][0]["material"]["name"], "PLA+")
        # A print in it, then renamed and deleted through cards: the print keeps it, then goes back to PLA
        self.forge("set", self.hook, "material", "pla-plus", "--json")
        for args, said in ((("action", "rename"), ("material", "PLA+"), ("name", "PLA Plus")), "PLA Plus"), \
                          ((("action", "delete"), ("material", "pla-plus")), "PLA Plus"):
            out = self.forge("chat", "material", chat=chat["key"], stdin=json.dumps(dict(args)))
            oid = out["proposal"]
            self.assertEqual(self.project(self.hook)["material"], "pla-plus")      # not before the press
            self.assertEqual(self.forge("chat", chat["id"], "accept", oid)["material"]["name"], said)
        self.assertEqual(out["card"]["prints_back_in_base"], 1)
        self.assertEqual(self.project(self.hook)["material"], "pla")
        for wrong, said in (({"action": "delete", "material": "pla"}, "one of Forge's own"),
                            ({"action": "new", "name": "PLA", "from": "pla"}, "there is a material PLA"),
                            ({"action": "new", "name": "Hot", "from": "pla", "settings": {"nozzle": 400}}, "Nozzle is"),
                            ({"action": "new", "name": "Hot", "from": "pla", "settings": {"layer_height": 0.1}}, "print's setting")):
            self.assertIn(said, self.forge("chat", "material", stdin=json.dumps(wrong), chat=chat["key"], fails=True))

    def test_its_answers_not_from_a_conversation(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        offer = self.propose(chat, changes=[{"model": 1, "infill": 20}])["proposal"]
        for args in (("chat", chat["id"], "accept", offer), ("chat", chat["id"], "drop", offer), ("chat", "open", self.hook)):
            self.assertIn("answered by the user", self.forge(*args, chat=chat["key"], fails=True))
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)

    def test_a_picture_with_the_message(self):
        """⌘V or a drop in either conversation's field (#5528): kept in Tasks' folder of pasted files, never a task's
        attachment; taken back with ✕; never from a conversation's own commands, which would have the clipboard"""
        shapes.write_stl(self.file("photo.png"), shapes.box(1, 1, 1))     # any bytes: paste.py goes by the name
        for where in (["chat"], ["design", "chat", "-"]):
            out = self.forge(*where, "paste", "--json", "--list", "chat", "--", self.file("photo.png"))["pasted"]
            self.assertEqual([(f["name"], f["image"]) for f in out], [("photo.png", True)])
            kept = out[0]["path"]
            self.assertTrue(kept.startswith(self.file(".local/state/nightdrive/tasks/pasted/chat-forge/")), kept)
            self.assertEqual(self.forge(*where, "unpaste", "--json", "--", kept)["removed"], [kept])
            self.assertFalse(os.path.exists(kept))
            self.assertIn("takes --json", self.forge(*where, "paste", "--task", "1", "--", self.file("photo.png"), fails=True))
            # Beside the models Claude has no Read: a file that isn't a picture would be a path it can't open
            with open(self.file("notes.pdf"), "w", encoding="ascii") as f:
                f.write("%PDF")
            if where == ["chat"]:
                self.assertIn("pictures only, not notes.pdf", self.forge(*where, "paste", "--json", "--", self.file("photo.png"),
                                                                         self.file("notes.pdf"), fails=True))
            else:
                self.assertEqual(len(self.forge(*where, "paste", "--json", "--", self.file("notes.pdf"))["pasted"]), 1)
            self.assertRegex(self.forge(*where, "paste", "--json", "--", self.file("photo.png"), chat="forge:x", fails=True),
                             "the user's to paste|answered by the user")

    def test_printing_refused_in_its_conversation(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        self.assertIn("doesn't print", self.forge("print", self.tall, "--yes", chat=chat["key"], fails=True))
        self.assertEqual(self.machine.files, {})


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Claude beside the models puts the parts of one whole in a group (#5456): a proposal's group, made only by the user's
accept; a new group needs two parts, one part may join a group the library has.
`.github/ci/check.py --test plugins/forge/lib/model_group_test.py`."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_chat_test  # noqa: E402
import shapes  # noqa: E402


class ModelGroups(unittest.TestCase):
    # The model chat test's throwaway home, fake printer and helpers, without running its tests again
    # (not bound to a name of this module: the loader would run the class's tests here too)
    setUp = model_chat_test.ModelChat.setUp
    file, forge = model_chat_test.ModelChat.file, model_chat_test.ModelChat.forge
    project, propose = model_chat_test.ModelChat.project, model_chat_test.ModelChat.propose

    def files(self, *names):
        for i, name in enumerate(names):
            shapes.write_stl(self.file(name), shapes.box(20 + i, 20, 10))
        return self.forge("chat", "open", "--json", "--file", *[self.file(n) for n in names])

    def accept(self, chat):
        offer = self.forge("chat", chat["id"], "offers")["offers"][-1]
        return offer, self.forge("chat", chat["id"], "accept", offer["id"])

    def test_two_parts_come_out_in_one_group(self):
        chat = self.files("case-lid.stl", "case-base.stl")
        self.propose(chat, group="Pencil Case", changes=[{"model": 1}, {"model": 2, "infill": 20}])
        self.assertEqual(self.forge("groups", "--json"), [])            # a proposal changes nothing
        offer, out = self.accept(chat)
        self.assertEqual(offer["group"], {"name": "Pencil Case", "joins": False})
        self.assertEqual([self.project(p).get("group") for p in out["prints"]], ["Pencil Case"] * 2)
        found = self.forge("groups", "--json")
        self.assertEqual([(g["name"], len(g["parts"])) for g in found], [("Pencil Case", 2)])

    def test_one_part_alone_gets_none(self):
        chat = self.files("hinge.stl")
        err = self.forge("chat", "propose", chat=chat["key"], fails=True,
                         stdin=json.dumps({"group": "Hinge", "changes": [{"model": 1}]}))
        self.assertIn("one part alone gets no group", err)
        self.assertEqual(self.forge("chat", chat["id"], "offers")["offers"], [])

    def test_a_part_joins_the_group_its_whole_has(self):
        self.forge("group", "Pencil Case", self.hook, self.tall, "--json")
        chat = self.files("case-lock.stl")
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertEqual(look["groups"][0]["name"], "Pencil Case")
        self.propose(chat, group="pencil case", changes=[{"model": 1}])   # any case: the group's own spelling stays
        offer, out = self.accept(chat)
        self.assertTrue(offer["group"]["joins"])
        self.assertEqual(self.project(out["prints"][0])["group"], "Pencil Case")
        self.assertEqual(len(self.forge("groups", "--json")[0]["parts"]), 3)

    def test_prints_in_the_library_grouped_with_nothing_else_changed(self):
        chat = self.forge("chat", "open", "--json", self.hook, self.tall)
        self.assertIsNone(self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]["group"])
        self.propose(chat, group="Desk Set", changes=[{"model": 1}, {"model": 2}])
        self.accept(chat)
        self.assertEqual({self.project(p)["group"] for p in (self.hook, self.tall)}, {"Desk Set"})
        # Already in it: nothing left to propose
        self.assertIn("it is so already", self.forge("chat", "propose", chat=chat["key"], fails=True,
                                                     stdin=json.dumps({"group": "Desk Set", "changes": [{"model": 1}]})))


if __name__ == "__main__":
    unittest.main()

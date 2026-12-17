#!/usr/bin/env python3
"""ChannelName.js (#5197): the search's word as a channel's name, run in node when it is there."""
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = shutil.which("node")


def parse(text):
    with open(os.path.join(HERE, "ChannelName.js")) as f:
        src = f.read().replace(".pragma library", "")
    out = subprocess.run([NODE, "-e", src + f"\nconsole.log(JSON.stringify(parse({json.dumps(text)})))"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@unittest.skipUnless(NODE, "no node")
class ChannelName(unittest.TestCase):
    def test_names(self):
        self.assertEqual({"name": "#hyprland", "why": ""}, parse(" hyprland "))
        self.assertEqual({"name": "#hyprland", "why": ""}, parse("#hyprland"))
        self.assertEqual({"name": "##rust", "why": ""}, parse("##rust"))
        self.assertEqual({"name": "&local", "why": ""}, parse("&local"))
        got = parse("python help, please")
        self.assertEqual("#python-help-please", got["name"])
        self.assertIn("no spaces", got["why"])
        self.assertEqual("", parse("x" * 60)["name"])
        self.assertIsNone(parse("  "))
        self.assertIsNone(parse("##"))


if __name__ == "__main__":
    unittest.main()

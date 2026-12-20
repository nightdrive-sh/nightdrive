#!/usr/bin/env python3
"""Claude's tools for the print under way (#5538): forge_print_status, _camera, _pause and _resume as mcp.json has them,
run the way Nightdrive's MCP server runs them (config/mcp/run.py), against the fake OctoPrint (fake_octoprint.py), with
no printer: `.github/ci/check.py --test plugins/forge/lib/print_tools_test.py`."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "config" / "mcp"))
import fake_octoprint as fake  # noqa: E402
import registry  # noqa: E402
import run  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402
from cli_test import COMMAND, SLICER  # noqa: E402

PICTURE = b"\xff\xd8\xff\xe0 the bed with a print on it \xff\xd9"
PLUGIN = HERE.parent


class PrintTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        fake.JOB_SECONDS = 600
        srv = fake.serve(0, shapes.KEY, PICTURE)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.machine = fake.Handler.printer
        (self.home / "bin").mkdir()
        slicer = self.home / "bin" / "slicer"
        slicer.write_text(SLICER, encoding="ascii")
        slicer.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
        env.update(HOME=str(self.home), FORGE_PRUSA_SLICER=str(slicer), FORGE_OCTOPRINT_KEY=shapes.KEY,
                   FORGE_OCTOPRINT_URL="http://127.0.0.1:%d" % srv.server_address[1])
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        tools, problems = registry.read_file(PLUGIN / "mcp.json", PLUGIN, "forge")
        self.assertEqual(problems, [])
        self.tools = {t.name: t for t in tools}

    def forge(self, *args):
        subprocess.run([COMMAND, *args], check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=100)

    def call(self, name):
        """The answer Claude gets: its text as JSON, and the pictures beside it."""
        answer = run.run(self.tools[name], {})
        text, *pictures = answer["content"]
        return json.loads(text["text"]), pictures

    def printing(self):
        hook = self.home / "pipe_hook.3mf"
        threemf.write(str(hook), shapes.box(30, 20, 10).on_bed(), [(0, 0)])
        self.forge("add", str(hook))
        self.forge("print", "pipe-hook", "--material", "petg", "--yes")

    def test_status_while_printing(self):
        self.printing()
        s, pictures = self.call("forge_print_status")
        self.assertEqual(pictures, [])
        self.assertEqual((s["state"], s["busy"], s["name"], s["material"], s["material_name"]),
                         ("printing", True, "pipe hook", "petg", "PETG"))
        self.assertGreaterEqual(s["progress"], 0)
        self.assertGreater(s["left"], 0)
        self.assertTrue(s["ends"])
        self.assertEqual(s["nozzle"], {"actual": 210, "target": 210})
        self.assertEqual(s["bed"]["target"], 60.0)
        self.assertGreater(s["layers"], 0)
        self.assertNotIn("last", s)                  # it is the one under way

    def test_status_without_a_print_tells_the_last(self):
        s, _ = self.call("forge_print_status")
        self.assertEqual((s["state"], s["last"]), ("idle", None))
        self.printing()
        self.forge("stop")
        s, _ = self.call("forge_print_status")
        self.assertFalse(s["busy"])
        last = s["last"]
        self.assertEqual((last["name"], last["state"], last["material_name"]), ("pipe hook", "stopped", "PETG"))
        self.assertNotIn("photo", last)              # the window's paths aren't Claude's

    def test_camera_is_a_picture_not_a_path(self):
        data, pictures = self.call("forge_print_camera")
        self.assertNotIn("image", data)
        self.assertEqual(data["bytes"], len(PICTURE))
        picture, = pictures
        self.assertEqual((picture["type"], picture["mimeType"]), ("image", "image/jpeg"))
        self.assertEqual(base64.b64decode(picture["data"]), PICTURE)

    def test_no_camera(self):
        fake.Handler.snapshot = None
        self.addCleanup(setattr, fake.Handler, "snapshot", PICTURE)
        with self.assertRaisesRegex(run.ToolError, "has no camera"):
            self.call("forge_print_camera")

    def test_pause_and_resume(self):
        for name in ("forge_print_pause", "forge_print_resume"):
            self.assertEqual(self.tools[name].cls, "act")      # the user allows each on screen (confirm.py)
        self.assertFalse([n for n in self.tools if "stop" in n or "cancel" in n])   # stopping for good is the user's
        with self.assertRaisesRegex(run.ToolError, "nothing is printing"):
            self.call("forge_print_pause")
        self.printing()
        did, _ = self.call("forge_print_pause")
        self.assertEqual((did["did"], did["name"]), ("pause", "pipe hook"))
        self.assertEqual(self.machine.state, "Paused")
        self.assertEqual(self.call("forge_print_status")[0]["state"], "paused")
        self.assertIsNone(self.call("forge_print_status")[0]["ends"])
        self.call("forge_print_resume")
        self.assertEqual(self.machine.state, "Printing")

    def test_watch_on_and_its_undo(self):
        """"Watch the print" (#4477): forge_print_watch turns Claude's watch on for the print under way, undone by its
        answer's was."""
        tool = self.tools["forge_print_watch"]
        self.assertEqual(tool.cls, "change")
        os.environ["FORGE_CLAUDE"] = "/bin/true"        # only that it is there: nothing looks in this test
        self.printing()
        answer = run.run(tool, {"watch": "on"})
        did = json.loads(answer["content"][0]["text"])
        self.assertEqual((did["name"], did["now"], did["was"]), ("pipe hook", "on", "off"))
        self.assertTrue(self.call("forge_print_status")[0]["guard"]["on"])
        undo = run.undo_argv(tool, {"watch": "on"}, answer)
        subprocess.run(undo, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60,
                       env={**os.environ, "PATH": str(PLUGIN / "bin") + ":" + os.environ.get("PATH", "")})
        self.assertFalse(self.call("forge_print_status")[0]["guard"]["on"])

    def test_forges_own_claude_may_not(self):
        """The conversation beside the models (NIGHTDRIVE_CHAT forge:…) keeps away from the printer (#4789)."""
        self.printing()
        with mock.patch.dict(os.environ, NIGHTDRIVE_CHAT="forge:test"):
            with self.assertRaisesRegex(run.ToolError, "Forge's Claude doesn't pause"):
                self.call("forge_print_pause")
        self.assertEqual(self.machine.state, "Printing")


if __name__ == "__main__":
    unittest.main()

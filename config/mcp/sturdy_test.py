#!/usr/bin/env python3
"""What one bad value or file must not take down (#4731): `.github/ci/check.py --test config/mcp/sturdy_test.py`.
A stdin text beginning with - (notes_append's "- milk") reaches the command, one broken mcp.json leaves out only its
own tools, a lone surrogate is refused before anything runs, an empty list leaves its group out, and
nightdrive_status leaves out a part whose fields are missing."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import registry  # noqa: E402
import run  # noqa: E402
import status  # noqa: E402
from run import ToolError  # noqa: E402


def plugin_tool(plugin, name):
    folder = REPO / "plugins" / plugin
    tools, problems = registry.read_file(folder / "mcp.json", folder, plugin)
    return next(t for t in tools if t.name == name)


def tool(area="nightdrive", name="nightdrive_x", **more):
    return {"name": name, "description": "A test.", "class": "read", "area": area,
            "inputSchema": {"type": "object", "properties": {}}, "command": ["true"], **more}


class StdinDash(unittest.TestCase):
    def test_notes_append_list(self):
        t = plugin_tool("notes", "notes_append")
        args = {"note": "Shopping", "text": "- milk\n- eggs"}
        run.check(t, args)
        argv, stdin = run.prepare(t, args)
        self.assertEqual(stdin, "- milk\n- eggs")

    def test_notes_create_and_translate(self):
        for plugin, name in [("notes", "notes_create"), ("translate", "translate_text")]:
            with self.subTest(name=name):
                t = plugin_tool(plugin, name)
                schema = t.spec["inputSchema"]
                args = {n: "x" for n in schema.get("required", [])}
                args["text"] = "--all"
                self.assertEqual(run.prepare(t, args)[1], "--all")

    def test_stdin_missing_name(self):
        t = SimpleNamespace(name="x_y", spec={"command": ["cat"], "stdin": "{text}"})
        with self.assertRaisesRegex(ToolError, "needs text"):
            run.prepare(t, {})

    def test_argv_still_guarded(self):
        t = SimpleNamespace(name="x_y", spec={"command": ["cat", "{text}"], "stdin": "{text}"})
        with self.assertRaisesRegex(ToolError, "begins with"):
            run.prepare(t, {"text": "- milk"})


class BrokenFile(unittest.TestCase):
    def test_area_of_another_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            core = Path(tmp)
            (core / "a.json").write_text(json.dumps({"tools": [tool(area=["a"], name="nightdrive_bad"),
                                                               tool(area={"a": 1}, name="nightdrive_bad2")]}))
            (core / "b.json").write_text(json.dumps({"tools": [tool(name="nightdrive_good")]}))
            tools, problems = registry.all_tools(core=core, active=core / "none")
            self.assertEqual(list(tools), ["nightdrive_good"])
            self.assertEqual(len(problems), 2)
            self.assertTrue(all("left out" in p for p in problems))

    def test_any_exception_leaves_only_that_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            path.write_text(json.dumps({"tools": [tool(name="nightdrive_one"), tool(name="nightdrive_two")]}))
            real = registry.problem

            def flaky(spec, *a, **k):
                if spec["name"] == "nightdrive_one":
                    raise RuntimeError("boom")
                return real(spec, *a, **k)
            with mock.patch.object(registry, "problem", flaky):
                tools, problems = registry.read_file(path, registry.HERE, None)
            self.assertEqual([t.name for t in tools], ["nightdrive_two"])
            self.assertIn("boom", problems[0])


class Surrogate(unittest.TestCase):
    def test_refused_by_check(self):
        t = plugin_tool("notes", "notes_append")
        for args in [{"note": "a", "text": "x\ud800"}, {"note": "\udfff", "text": "x"}]:
            with self.subTest(args=args), self.assertRaisesRegex(ToolError, "valid Unicode"):
                run.check(t, args)

    def test_nested(self):
        self.assertTrue(run.unencodable(["a", {"b": "\ud800"}]))
        self.assertTrue(run.unencodable({"\ud800": 1}))
        self.assertIsNone(run.unencodable(["a", {"b": "ä"}, 1, None]))

    def test_execute_starts_nothing(self):
        t = SimpleNamespace(name="x_y", spec={}, dir=HERE)
        with mock.patch.object(subprocess, "Popen") as popen, self.assertRaisesRegex(ToolError, "valid Unicode"):
            run.execute(t, ["cat"], "\ud800", 5)
        popen.assert_not_called()


class EmptyList(unittest.TestCase):
    def test_group_left_out(self):
        self.assertEqual(run.expand(["cmd", ["--in", "{t}"], "{x}"], {"t": [], "x": "x"}), ["cmd", "x"])
        self.assertEqual(run.expand(["cmd", ["--in", "{t}"]], {"t": ["a", "b"]}), ["cmd", "--in", "a", "b"])

    def test_whole_placeholder_outside_group(self):
        self.assertEqual(run.expand(["cmd", "{t}"], {"t": []}), ["cmd"])


class Status(unittest.TestCase):
    def test_displays_missing_field(self):
        for out in ['[{"name": "DP-1"}]', '[{"name": "DP-1", "width": 1, "height": 1, "refreshRate": "x", '
                    '"scale": 1}]', '[1]', '{"a": 1}']:
            with self.subTest(out=out), mock.patch.object(status, "run", return_value=out):
                self.assertIsNone(status.displays())

    def test_displays_whole(self):
        out = '[{"name": "DP-1", "width": 2560, "height": 1440, "refreshRate": 59.9, "scale": 1.25}]'
        with mock.patch.object(status, "run", return_value=out):
            self.assertEqual(status.displays(), ["DP-1: 2560×1440 @ 60 Hz, scale 1.25"])

    def test_region_missing_field(self):
        for out in ['{"name": "Finland"}', '[]', '"x"']:
            with self.subTest(out=out), mock.patch.object(status, "run", return_value=out):
                self.assertIsNone(status.region())


if __name__ == "__main__":
    unittest.main()

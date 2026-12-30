#!/usr/bin/env python3
"""The count of the GPU's queues (#6360), from a made-up /proc: nothing here opens a GPU."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gpu_queues  # noqa: E402

RO = "ffff80000000-ffff80004000 r--s 119b34000 00:06 456   /dev/dri/renderD128\n"
RW = "ffff80004000-ffff80008000 rw-s 119b38000 00:06 456   /dev/dri/renderD128\n"
LIB = "ffff90000000-ffff90004000 r--p 00000000 00:1f 789   /usr/lib64/libEGL.so\n"


class Count(unittest.TestCase):
    def users(self, programs):
        """programs: {pid: (its clients, its maps)}, the lowest pid the oldest."""
        opened = mock.mock_open()

        def read(path, *_, **__):
            return mock.mock_open(read_data=programs[int(path.split("/")[2])][1])()
        opened.side_effect = read
        with mock.patch.object(gpu_queues.os, "listdir", lambda _: ["self", *map(str, programs)]), \
                mock.patch.object(gpu_queues, "memory", lambda pid: programs[int(pid)][0]), \
                mock.patch.object(gpu_queues.gpu_who, "began", int), mock.patch.object(gpu_queues, "open", opened, create=True):
            return gpu_queues.users()

    def test_pages_less_address_spaces(self):
        self.assertEqual(self.users({
            10: ({"1": False, "2": True}, RO * 4 + RW * 9 + LIB),       # a desktop with three windows
            11: ({"3": True}, RO + RW),                                 # opened the GPU, drew nothing
            12: ({"2": True}, RO),                                      # has 10's file, and a queue of its own
            13: ({"4": False}, LIB)}), {10: 3, 12: 1})

    def test_short(self):
        self.assertEqual(gpu_queues.short(1, None), "")        # no limit on this GPU
        self.assertEqual(gpu_queues.short(2, (24, {"a": 9})), "")
        self.assertIn("this needs 2", gpu_queues.short(2, (25, {})))
        # One's many don't stand for another's that are still to come
        self.assertIn("(10 by sandboxes), 7 more are kept", gpu_queues.short(2, (19, {"a": 10, "b": 0})))

    def test_which_container(self):
        ident = "25ab34b7d437" + "0" * 52
        for cgroup, box in ((f"0::/user.slice/x/libpod-{ident}.scope/container\n", ident[:12]), ("0::/user.slice/app.scope\n", "")):
            with mock.patch.object(gpu_queues, "open", mock.mock_open(read_data=cgroup), create=True):
                self.assertEqual(gpu_queues.box(1), box)

    def test_only_an_m5_has_the_limit(self):
        for compatible, pool in ((b"apple,agx-g17c\0apple,agx-g17s\0", 32), (b"apple,agx-t6021\0", 0)):
            with mock.patch.object(gpu_queues.glob, "glob", lambda _: ["x"]), \
                    mock.patch.object(gpu_queues, "open", mock.mock_open(read_data=compatible), create=True):
                self.assertEqual(gpu_queues.pool(), pool)
        with mock.patch.object(gpu_queues.glob, "glob", lambda _: []):
            self.assertIsNone(gpu_queues.taken())


if __name__ == "__main__":
    unittest.main()

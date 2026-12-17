"""The GPU's qemu modules (#1572): Fedora's virtio-vga-gl doesn't pull in virtio-gpu-gl-device, and qemu asked for a
device whose module is missing crashes with nothing in its log. need_qemu looks at qemu's device list first, and a
missing part is refused with the packages to install, the headless GPU too; the command line uses each arch's own."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out
from ctl_testcase import FAKE_QEMU, QEMU, Ctl  # noqa: E402

DEVICE_HELP = "[[ $1 == -device && $2 == help ]] && { echo 'name \"virtio-vga\", bus PCI'; exit 0; }\n"


class GpuParts(Ctl):
    def setUp(self):
        super().setUp()
        self.make("a")

    def qemu_lists(self, *devices):
        """The fake qemu's device list: only DEVICES."""
        lines = "".join(f'echo \'name "{d}", bus PCI\'; ' for d in devices)
        self.assertIn(DEVICE_HELP, FAKE_QEMU)
        fake = FAKE_QEMU.replace(DEVICE_HELP, f"[[ $1 == -device && $2 == help ]] && {{ {lines}exit 0; }}\n")
        self.write("path/" + QEMU, fake, 0o755)

    def test_a_missing_gl_part_is_named_with_its_package(self):
        self.qemu_lists("virtio-vga", "virtio-vga-gl")
        err = self.fails("start", "a", GARAGE_HEADLESS="")
        self.assertIn("virtio-gpu-gl-device", err)
        self.assertIn("qemu-device-display-virtio-gpu-gl", err)
        self.assertIn("a stopped", self.ok("states"))

    def test_every_part_there_starts(self):
        self.qemu_lists("virtio-vga", "virtio-vga-gl", "virtio-gpu-gl-device")
        # No window: its qemu is the fake one, and the overlay's qs one that does nothing
        self.write("path/qs", "#!/bin/sh\n", 0o755)
        self.ok("start", "a", GARAGE_HEADLESS="", XDG_RUNTIME_DIR=self.tmp)
        self.addCleanup(self.run_ctl, "kill", "a")
        self.assertNotIn("stopped", self.ok("states"))

    def test_headless_needs_only_its_plain_gpu(self):
        self.qemu_lists("virtio-gpu-pci")
        self.assertIn("virtio-vga", self.fails("start", "a"))
        self.qemu_lists("virtio-vga")
        self.ok("start", "a")
        self.addCleanup(self.run_ctl, "kill", "a")

    def test_each_arch_headless_gpu(self):
        self.assertIn("-device virtio-vga \\\n", self.ok("cmdline", "a"))
        self.assertIn("-device virtio-gpu-pci \\\n", self.ok("cmdline", "a", GARAGE_ARCH="aarch64"))


if __name__ == "__main__":
    unittest.main()

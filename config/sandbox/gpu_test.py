#!/usr/bin/env python3
"""What a sandbox's container gets of the host's graphics (`gpu`) and what a start that failed says (`inside logs`), #6054:
run with `.github/ci/check.py --test config/sandbox/gpu_test.py`. The host is a made-up folder of files."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = "usr/lib64"


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class Gpu(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def file(self, *paths):
        for p in paths:
            (self.root / p).parent.mkdir(parents=True, exist_ok=True)
            (self.root / p).write_text("")

    def node(self, name, driver):
        self.file(f"dev/dri/{name}")
        (self.root / "drivers" / driver).mkdir(parents=True, exist_ok=True)
        device = self.root / "sys/class/drm" / name / "device"
        device.mkdir(parents=True)
        (device / "driver").symlink_to(self.root / "drivers" / driver)

    def nvidia(self):
        self.node("renderD128", "nvidia")
        self.file("dev/nvidia0", "dev/nvidiactl", "dev/nvidia-modeset", "dev/nvidia-uvm", f"{LIB}/libEGL_nvidia.so.620.1",
                  f"{LIB}/libnvidia-allocator.so.620.1", f"{LIB}/libnvidia-ml.so.620.1", f"{LIB}/gbm/dri_gbm.so",
                  "usr/share/glvnd/egl_vendor.d/10_nvidia.json", "usr/share/glvnd/egl_vendor.d/50_mesa.json",
                  "usr/share/vulkan/icd.d/nvidia_icd.x86_64.json", "usr/share/vulkan/icd.d/nvidia_icd.i686.json")
        (self.root / LIB / "libEGL_nvidia.so.0").symlink_to("libEGL_nvidia.so.620.1")
        (self.root / LIB / "gbm/nvidia-drm_gbm.so").symlink_to("../libnvidia-allocator.so.620.1")

    def gpu(self, code=0):
        p = subprocess.run([str(HERE / "gpu"), str(self.root)], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, code, p.stderr)
        lines = p.stdout.splitlines()
        self.said = p.stderr
        return list(zip(lines[::2], lines[1::2], strict=True))

    def test_mesas_gpu_needs_only_its_node(self):
        self.node("renderD128", "asahi")
        self.assertEqual(self.gpu(), [("--device", "/dev/dri/renderD128")])

    def test_nvidias_comes_with_the_hosts_libraries(self):
        self.nvidia()
        got = self.gpu()
        self.assertEqual([v for k, v in got if k == "--device"],
                         ["/dev/dri/renderD128", "/dev/nvidiactl", "/dev/nvidia-modeset", "/dev/nvidia0"])
        mounts = dict(v.removesuffix(":ro").split(":")[::-1] for k, v in got if k == "-v")
        # By the names they're looked for, each from the file its link leads to; not CUDA's, Mesa's or 32-bit ones
        self.assertEqual(mounts, {to: f"{self.root}{of}" for to, of in {
            f"/{LIB}/libEGL_nvidia.so.0": f"/{LIB}/libEGL_nvidia.so.620.1",
            f"/{LIB}/libEGL_nvidia.so.620.1": f"/{LIB}/libEGL_nvidia.so.620.1",
            f"/{LIB}/libnvidia-allocator.so.620.1": f"/{LIB}/libnvidia-allocator.so.620.1",
            f"/{LIB}/gbm/nvidia-drm_gbm.so": f"/{LIB}/libnvidia-allocator.so.620.1",
            "/usr/share/glvnd/egl_vendor.d/10_nvidia.json": "/usr/share/glvnd/egl_vendor.d/10_nvidia.json",
            "/usr/share/vulkan/icd.d/nvidia_icd.x86_64.json": "/usr/share/vulkan/icd.d/nvidia_icd.x86_64.json"}.items()})

    def aurora(self, driver="drm_aurora"):
        """Its files as Aurora's packages have them on an M5 Max (Fedora 45)."""
        self.node("renderD128", driver)
        self.file(f"{LIB}/libEGL_mesa.so.0.0.0", f"{LIB}/libGLX_mesa.so.0.0.0", f"{LIB}/libgallium-27.0.0-devel.so",
                  f"{LIB}/libgbm.so.1.0.0", f"{LIB}/gbm/dri_gbm.so", f"{LIB}/libvulkan_aurora.so", f"{LIB}/libvulkan_radeon.so",
                  "usr/share/glvnd/egl_vendor.d/50_mesa.json", "usr/share/vulkan/icd.d/aurora_icd.aarch64.json",
                  "usr/share/vulkan/icd.d/radeon_icd.aarch64.json", "usr/share/drirc.d/00-aurora-defaults.conf",
                  "usr/share/drirc.d/00-mesa-defaults.conf")
        for name, to in (("libEGL_mesa.so.0", "libEGL_mesa.so.0.0.0"), ("libGLX_mesa.so.0", "libGLX_mesa.so.0.0.0"),
                         ("libgbm.so.1", "libgbm.so.1.0.0")):
            (self.root / LIB / name).symlink_to(to)

    def test_auroras_comes_with_the_hosts_mesa(self):
        self.aurora()
        got = self.gpu()
        self.assertEqual([v for k, v in got if k == "--device"], ["/dev/dri/renderD128"])
        mounts = dict(v.removesuffix(":ro").split(":")[::-1] for k, v in got if k == "-v")
        # Over the image's by the names programs look for; not the other GPUs' drivers, nor what the image has the same
        same = (f"/{LIB}/libgallium-27.0.0-devel.so", f"/{LIB}/gbm/dri_gbm.so", f"/{LIB}/libvulkan_aurora.so",
                "/usr/share/vulkan/icd.d/aurora_icd.aarch64.json", "/usr/share/drirc.d/00-aurora-defaults.conf")
        self.assertEqual(mounts, {f"/{LIB}/libEGL_mesa.so.0": f"{self.root}/{LIB}/libEGL_mesa.so.0.0.0",
                                  f"/{LIB}/libGLX_mesa.so.0": f"{self.root}/{LIB}/libGLX_mesa.so.0.0.0",
                                  f"/{LIB}/libgbm.so.1": f"{self.root}/{LIB}/libgbm.so.1.0.0",
                                  **{f: f"{self.root}{f}" for f in same}})

    def test_auroras_other_driver_is_known_too(self):
        self.aurora("aurora")
        self.assertIn(("-v", f"{self.root}/{LIB}/libvulkan_aurora.so:/{LIB}/libvulkan_aurora.so:ro"), self.gpu())

    def test_another_gpu_beside_nvidias_is_the_one_used(self):
        self.nvidia()
        self.node("renderD129", "i915")
        self.assertEqual(self.gpu(), [("--device", "/dev/dri/renderD129")])

    def test_what_is_missing_is_said(self):
        self.assertEqual(self.gpu(code=1), [])
        self.assertIn("needs a GPU render node", self.said)
        self.node("renderD128", "nvidia")
        self.assertEqual(self.gpu(code=1), [])
        self.assertIn("libEGL_nvidia.so.0", self.said)

    def test_aurora_without_its_mesa_is_said(self):
        self.node("renderD128", "drm_aurora")
        self.assertEqual(self.gpu(code=1), [])
        self.assertIn("mesa-aurora-dri-drivers", self.said)


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class Logs(unittest.TestCase):
    def test_a_repeated_line_is_said_once_and_keymap_warnings_not_at_all(self):
        # log_end alone, from the script's text: the rest of `inside` reads the container's own paths
        text = (HERE / "inside").read_text()
        body = "log_end() {" + text.split("log_end() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        log = "\x1b[1;31mfirst\x1b[0m\n> Warning: a key\n" + "CREATE_DUMB failed\n" * 50 + "ERR last\n"
        def said(*args, log=log):
            return subprocess.run(["bash", "-c", body + 'log_end "$@"', "_", *args], input=log, capture_output=True, text=True,
                                  timeout=30, env={"PATH": os.environ["PATH"]}).stdout.splitlines()
        self.assertEqual(said("KWin", "15"), ["== KWin", "first", "CREATE_DUMB failed", "ERR last"])
        self.assertEqual(said("KWin", "15", "^ERR"), ["== KWin", "ERR last"])
        self.assertEqual(said("KWin", "15", log=""), ["== KWin", "(nothing)"])


if __name__ == "__main__":
    unittest.main()

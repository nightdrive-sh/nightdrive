"""reboot-required: core packages installed after the boot, kernels by any name, nothing else."""
import importlib.machinery, importlib.util, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("reboot_required", os.path.join(HERE, "reboot-required"))
spec = importlib.util.spec_from_loader("reboot_required", loader)
R = importlib.util.module_from_spec(spec)
loader.exec_module(R)


class RebootTest(unittest.TestCase):
    def test_after_boot_only_core(self):
        rows = [("glibc", 50), ("systemd", 200), ("kernel-fairydust", 300), ("kernel-devel", 300),
                ("firefox", 400), ("kernel-headers", 400), ("kerneloops", 400)]
        self.assertEqual(R.check(rows, 100), ["kernel-fairydust", "systemd"])
        self.assertEqual(R.check(rows, 1000), [])


if __name__ == "__main__":
    unittest.main()

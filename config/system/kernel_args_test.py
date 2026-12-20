"""kernel-args (#5566): the arguments reach the files a new kernel's line comes from, are taken away by name, and the
check sees where one is missing. Files in a temporary directory; grubby and the real /etc are never touched."""
import importlib.machinery, importlib.util, os, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("kernel_args", os.path.join(HERE, "kernel-args"))
spec = importlib.util.spec_from_loader("kernel_args", loader)
K = importlib.util.module_from_spec(spec)
loader.exec_module(K)

GRUB = 'GRUB_TIMEOUT=5\nGRUB_CMDLINE_LINUX_DEFAULT="rhgb quiet rootflags=subvol=root"\nGRUB_ENABLE_BLSCFG=true\n'
# This Mac's files when 7.3.9-fairydust5 lost the notch: the booted line had it, /etc/kernel/cmdline not
PROC = "BOOT_IMAGE=(hd0,gpt3)/vmlinuz-7.3.9 root=UUID=x ro rhgb quiet appledrm.show_notch=1\n"
CMDLINE = "root=UUID=x ro rootflags=subvol=root  rhgb quiet rootflags=subvol=root\n"


class KernelArgsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.p = {k: os.path.join(self.dir.name, k) for k in ("cmdline", "grub", "proc")}

    def tearDown(self):
        self.dir.cleanup()

    def put(self, **files):
        for k, text in files.items():
            with open(self.p[k], "w") as f:
                f.write(text)

    def get(self, k):
        with open(self.p[k]) as f:
            return f.read()

    def test_update_replaces_by_name(self):
        self.assertEqual(K.update("ro appledrm.show_notch=0 quiet", [K.NOTCH]), "ro quiet appledrm.show_notch=1")
        self.assertEqual(K.update("ro quiet appledrm.show_notch=1", [K.NOTCH]), "ro quiet appledrm.show_notch=1")
        self.assertEqual(K.update("ro vt.global_cursor_default=0 quiet", remove=[K.NO_CURSOR]), "ro quiet")

    def test_add_reaches_new_kernels(self):
        self.put(cmdline=CMDLINE, grub=GRUB, proc=PROC)
        self.assertEqual(K.check([K.NOTCH, K.NO_CURSOR], **self.p),
                         {K.NOTCH: ["new kernels"], K.NO_CURSOR: ["new kernels", "this boot"]})
        K.edit_files([K.NOTCH, K.NO_CURSOR], **self.p)
        self.assertTrue(self.get("cmdline").startswith("root=UUID=x ro rootflags=subvol=root rhgb quiet"))
        self.assertTrue(self.get("cmdline").endswith("appledrm.show_notch=1 vt.global_cursor_default=0\n"))
        # Fedora's file has no GRUB_CMDLINE_LINUX, which grubby leaves alone: added, the rest as it was
        self.assertEqual(self.get("grub"), GRUB + 'GRUB_CMDLINE_LINUX="appledrm.show_notch=1 vt.global_cursor_default=0"\n')
        self.assertEqual(K.check([K.NOTCH, K.NO_CURSOR], **self.p), {K.NO_CURSOR: ["this boot"]})
        # Again changes nothing
        before = self.get("cmdline"), self.get("grub")
        K.edit_files([K.NOTCH, K.NO_CURSOR], **self.p)
        self.assertEqual((self.get("cmdline"), self.get("grub")), before)

    def test_remove(self):
        self.put(cmdline="ro quiet vt.global_cursor_default=0\n",
                 grub=GRUB + 'GRUB_CMDLINE_LINUX="vt.global_cursor_default=0 appledrm.show_notch=1"\n', proc=PROC)
        K.edit_files(remove=[K.NO_CURSOR], **self.p)
        self.assertEqual(self.get("cmdline"), "ro quiet\n")
        self.assertIn('GRUB_CMDLINE_LINUX="appledrm.show_notch=1"\n', self.get("grub"))
        self.assertIn('GRUB_CMDLINE_LINUX_DEFAULT="rhgb quiet rootflags=subvol=root"', self.get("grub"))

    def test_missing_files(self):
        # No /etc/kernel/cmdline: made from the booted line, as kernel-install would take it. No GRUB: left so.
        self.put(proc=PROC)
        K.edit_files([K.NO_CURSOR], **self.p)
        self.assertEqual(self.get("cmdline"), "root=UUID=x ro rhgb quiet appledrm.show_notch=1 vt.global_cursor_default=0\n")
        self.assertFalse(os.path.exists(self.p["grub"]))
        os.remove(self.p["cmdline"])
        K.edit_files(remove=[K.NO_CURSOR], **self.p)
        self.assertFalse(os.path.exists(self.p["cmdline"]))
        self.assertEqual(K.check([K.NOTCH], **self.p), {})

    def test_grub_line_shapes(self):
        # A comment after the value is kept, the value updated (it once swallowed the comment into the quotes)
        text = GRUB + 'GRUB_CMDLINE_LINUX="rd.luks.uuid=luks-abc rhgb quiet" # set by anaconda\n'
        new = K.grub_update(text, [K.NOTCH])
        self.assertIn('GRUB_CMDLINE_LINUX="rd.luks.uuid=luks-abc rhgb quiet appledrm.show_notch=1" # set by anaconda\n', new)
        self.assertEqual(K.grub_update(new, [K.NOTCH]), new)
        self.assertEqual(K.grub_line(new), "rd.luks.uuid=luks-abc rhgb quiet appledrm.show_notch=1")
        self.assertEqual(K.grub_line(GRUB + "GRUB_CMDLINE_LINUX=quiet # x\n"), "quiet")
        # A shape of the user's own: left as it is, never a second line, and not checked
        for odd in ('GRUB_CMDLINE_LINUX=foo bar\n', 'GRUB_CMDLINE_LINUX="$X quiet"\n', 'export GRUB_CMDLINE_LINUX="q"\n'):
            self.assertEqual(K.grub_update(GRUB + odd, [K.NOTCH]), GRUB + odd)
            self.assertIsNone(K.grub_line(GRUB + odd))
        self.put(cmdline="ro appledrm.show_notch=1\n", grub=GRUB + "GRUB_CMDLINE_LINUX=foo bar\n", proc=PROC)
        self.assertEqual(K.check([K.NOTCH], **self.p), {})

    def test_users_own_value_kept(self):
        # appledrm.show_notch=0 set by the user: not missing, so update doesn't put =1 back
        self.put(cmdline="ro appledrm.show_notch=0\n", grub=GRUB, proc="ro appledrm.show_notch=0\n")
        self.assertEqual(K.check([K.NOTCH], **self.p), {})

    def test_wanted(self):
        conf = os.path.join(self.dir.name, "plymouthd.conf")
        self.assertEqual(K.wanted("pc", conf), [])
        with open(conf, "w") as f:
            f.write("[Daemon]\nTheme=nightdrive\nDeviceScale=1\n")
        self.assertEqual(K.wanted("asahi", conf), [K.NOTCH, K.NO_CURSOR])
        with open(conf, "w") as f:
            f.write("[Daemon]\nTheme=bgrt\n")
        self.assertEqual(K.wanted("asahi", conf), [K.NOTCH])


if __name__ == "__main__":
    unittest.main()

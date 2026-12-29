"""The boot splash (config/splash, #6255): the disk's password is asked as the login screen asks one, so its colours and
sizes are the login screen's; every picture the script shows is drawn; and it is drawn for the laptop's own screen at its
scale. Whether it asks and opens a disk is seen with splash-vm. The test is here, not beside the splash, as a change in
that folder makes everyone's `nightdrive update` build their initramfs anew."""
import json, os, re, shutil, struct, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.dirname(HERE)
SPLASH = os.path.join(CONFIG, "splash")
AURORA = "/usr/lib/aurora/aurora-initrd-root"
CRYPTSETUP = "/usr/bin/systemd-cryptsetup"
FONTS = "/usr/share/fonts/jetbrains-mono-fonts/JetBrainsMono-Bold.otf"


def read(*path):
    with open(os.path.join(CONFIG, *path)) as f:
        return f.read()


def png_size(path):
    with open(path, "rb") as f:
        return struct.unpack(">2I", f.read(24)[16:])


class Look(unittest.TestCase):
    def setUp(self):
        self.login, self.logo = read("greeter", "LoginView.qml"), read("greeter", "NightdriveLogo.qml")
        self.images, self.script = read("splash", "images.sh"), read("splash", "nightdrive.script")

    def qml(self, text, name):
        return re.search(rf"\b{name}: \"?([#\w.]+)", text).group(1)

    def value(self, name):
        text = self.images if re.search(rf"\b{name}='?[#\d]", self.images) else self.script
        return re.search(rf"\b{name} ?= ?'?([#\w.]+)", text).group(1)

    def test_colours_are_the_login_screens(self):
        for ours, theirs in ("TEXT", "text"), ("ACCENT", "accent"), ("VIOLET", "violet"), ("DANGER", "danger"):
            self.assertEqual(self.value(ours), self.qml(self.login, f"property color {theirs}"), ours)

    def test_sizes_are_the_login_screens(self):
        size = int(self.qml(self.login, "property int promptSize"))
        self.assertEqual(int(self.value("PROMPT_PX")), size)
        self.assertEqual(float(self.value("CELL")), 0.6 * size)
        logo = int(re.search(r"NightdriveLogo \{.*?pixelSize: (\d+)", self.login, re.S).group(1))
        self.assertEqual(int(self.value("LOGO_PX")), logo)
        self.assertAlmostEqual(float(self.value("LOGO_PITCH")), (0.6 - 0.04) * logo)
        self.assertAlmostEqual(float(self.value("LOGO_W")), 10 * (0.6 - 0.04) * logo)
        self.assertAlmostEqual(float(self.value("CURSOR_GAP")), 0.12 * logo)
        self.assertIn(f"y: logo.height + {self.value('LOGO_GAP')}", self.login)
        self.assertIn(f"width: {self.value('FIELD_CELLS')} * view.cell", self.login)

    def test_times_are_the_login_screens(self):
        self.assertEqual(self.value("T_LETTER"), self.qml(self.logo, "property int typeInterval"))
        self.assertEqual(self.value("T_FIRST"), self.qml(self.login, "startDelay"))
        self.assertIn(f"interval: {re.search(r'T_PROMPT = T_DONE [+] (\d+)', self.script).group(1)}\n", self.login)
        self.assertIn(f"interval: view.busy ? {self.value('BLINK_BUSY')} : {self.value('BLINK')};", self.login)

    def test_names_read_in_functions_are_the_scripts(self):
        """A name a function reads before the script has set it becomes the function's own: `star`, without its [0],
        left the first typed character unseen."""
        outside = re.sub(r"^fun .*?^  \}$|^fun .*$", "", self.script, flags=re.S | re.M)
        for name in set(re.findall(r"\bglobal\.(\w+)", self.script)):
            self.assertRegex(outside, rf"(?m)(^|; |\) ){name}(\[\w+\])? = ", name)

    def test_script_closes_what_it_opens(self):
        code = re.sub(r'"[^"\n]*"|#.*', "", self.script)
        for a, b in "()", "{}", "[]":
            self.assertEqual(code.count(a), code.count(b), a + b)


class Questions(unittest.TestCase):
    """What each program that asks for the disk's password calls it, and what the splash asks then."""

    def setUp(self):
        self.script = read("splash", "nightdrive.script")

    def kind(self, question, enclave):
        """kind_of's answer, by its own lines in their order"""
        body = re.search(r"^fun kind_of\(question\)\n(.*?)^  \}", self.script, re.S | re.M).group(1)
        code = [x.strip() for x in body.splitlines()[1:] if not x.strip().startswith("#")]
        for line in code:
            m = re.fullmatch(r'(?:if \((ENCLAVE && )?(?:contains\(question, "([^"]+)"\)|question == "")\) )?return "(\w+)";', line)
            self.assertTrue(m, line)
            needs, word, answer = m.groups()
            if not line.startswith("if") or (word in question if word else question == "") and (enclave or not needs):
                return answer
        self.fail("kind_of ends without an answer")

    def test_the_disks_password(self):
        for enclave in False, True:
            for q in ("Unlock Aurora root:", "Please enter passphrase for disk root:", "",
                      "Please enter passphrase or recovery key for disk Aurora (root):",
                      "Please enter passphrase for disk SPINPOINT (luks-1):"):
                self.assertEqual(self.kind(q, enclave), "disk", q)

    def test_the_secure_enclaves_token_takes_the_password(self):
        self.assertEqual(self.kind("Please enter LUKS2 token PIN:", True), "enclave")
        self.assertRegex(self.script, r'(?s)fun draw_prompt\(\).*?if \(kind == "pin"\) centred\(prompt, pin_image')

    def test_the_root_the_enclave_did_not_open(self):
        """Its passphrase question isn't a wrong password's: the splash says what to type. Another disk's names that disk."""
        body = re.search(r"^fun is_refused\(question\)\n(.*?)^  \}", self.script, re.S | re.M).group(1)
        self.assertIn('if (!ENCLAVE || !contains(question, "for disk")) return 0;', body)
        words = re.findall(r'contains\(question, "([^"]+)"\)', body.split("return 0;")[1])
        for q, yes in (("root:", True), ("Aurora (root):", True), ("Aurora (root) on /:", True), ("root on /:", True),
                       ("fedora-root (luks-1):", False), ("home:", False)):
            self.assertEqual(any(w in "Please enter passphrase for disk " + q for w in words), yes, q)

    def test_a_pin_is_a_pin(self):
        self.assertEqual(self.kind("Please enter LUKS2 token PIN:", False), "pin")
        for enclave in False, True:
            for q in "Please enter TPM2 PIN:", "Please enter security token PIN:":
                self.assertEqual(self.kind(q, enclave), "pin", q)

    def test_another_programs_question(self):
        self.assertEqual(self.kind("Password for the network:", True), "other")

    @unittest.skipUnless(os.path.exists(AURORA), "not on Aurora")
    def test_auroras_words(self):
        with open(AURORA) as f:
            text = f.read()
        self.assertIn("'Unlock Aurora root:'", text)
        said = re.findall(r"omarchy_mac_encrypt_fail '([^']* did not unlock [^']*)'", text)
        self.assertGreaterEqual(len(said), 2)
        # Only the one after three tries is a wrong password
        self.assertEqual(len([x for x in said if "root passphrase did not unlock" in x]), 1)
        for words in "did not unlock", "root passphrase did not unlock":
            self.assertIn(f'contains(text, "{words}")', self.script)

    @unittest.skipUnless(os.path.exists(CRYPTSETUP), "no systemd-cryptsetup")
    def test_systemds_words(self):
        with open(CRYPTSETUP, "rb") as f:
            text = f.read()
        for q in b"Please enter %s for disk %s:", b"Please enter LUKS2 token PIN:", b"Please enter TPM2 PIN:":
            self.assertIn(q, text)


@unittest.skipUnless(shutil.which("magick") and os.path.exists(FONTS), "no ImageMagick or JetBrains Mono")
class Theme(unittest.TestCase):
    def test_every_picture_at_the_scale(self):
        script = read("splash", "nightdrive.script")
        with tempfile.TemporaryDirectory() as d:
            for scale, (w, h) in (2, (1200, 800)), (1.5, (900, 600)):
                out = os.path.join(d, str(scale))
                subprocess.run([os.path.join(SPLASH, "install.sh"), "theme", out, str(w), str(h), str(scale)], check=True,
                               capture_output=True)
                with open(os.path.join(out, "nightdrive.script")) as f:
                    self.assertEqual(f.readline(), f"SCALE = {scale};\n")
                    self.assertRegex(f.readline(), r"^CAPSLOCK = [01];$")
                    self.assertRegex(f.readline(), r"^ENCLAVE = [01];$")
                names = re.findall(r'Image\("([\w-]+)\.png"\)', script) + re.findall(r'words\("([\w-]+)"', script)
                names += [f"logo-{i:02}" for i in range(1, 11)] + [f"logo-cursor-{i}" for i in range(7)]
                names += [f"spinner-{i}" for i in range(30)]
                self.assertGreater(len(names), 50)
                for n in names:
                    self.assertTrue(os.path.exists(os.path.join(out, n + ".png")), n)
                self.assertEqual(png_size(os.path.join(out, "background.png")), (w, h))
                self.assertEqual(png_size(os.path.join(out, "cursor.png")), (int(12 * scale + 0.5), int(27 * scale + 0.5)))
                self.assertEqual(png_size(os.path.join(out, "prompt.png"))[0], int(14 * 12 * scale + 0.5))


@unittest.skipUnless(shutil.which("jq"), "no jq")
class Screen(unittest.TestCase):
    def screen(self, connectors, monitors=None):
        """screen.sh's answer. connectors: name → (its modes, its width in cm or None); monitors: hyprctl's, None with
        no desktop"""
        with tempfile.TemporaryDirectory() as d:
            for name, (modes, cm) in connectors.items():
                c = os.path.join(d, "drm", "card1-" + name)
                os.makedirs(c)
                with open(os.path.join(c, "status"), "w") as f:
                    f.write("connected\n" if modes is not None else "disconnected\n")
                with open(os.path.join(c, "modes"), "w") as f:
                    f.write("".join(m + "\n" for m in (modes or [""])))      # sysfs's empty one has a size too
                with open(os.path.join(c, "edid"), "wb") as f:
                    f.write(bytes(21) + bytes([cm]) + bytes(106) if cm else b"")
            os.makedirs(os.path.join(d, "bin"))
            with open(os.path.join(d, "bin", "hyprctl"), "w") as f:
                f.write("#!/bin/sh\n" + (f"cat <<'E'\n{json.dumps(monitors)}\nE\n" if monitors is not None
                                         else "echo 'HYPRLAND_INSTANCE_SIGNATURE not set!'; exit 1\n"))
            os.chmod(os.path.join(d, "bin", "hyprctl"), 0o755)
            env = {**os.environ, "SPLASH_DRM": os.path.join(d, "drm"), "PATH": os.path.join(d, "bin") + ":" + os.environ["PATH"]}
            return subprocess.run([os.path.join(SPLASH, "screen.sh")], env=env, check=True, capture_output=True,
                                  text=True).stdout.strip()

    def test_the_desktops_scale(self):
        mac = {"eDP-1": (["3456x2234"], None), "DP-1": (None, None)}
        self.assertEqual(self.screen(mac, [{"name": "eDP-1", "width": 3456, "height": 2234, "scale": 2.0}]), "3456 2234 2")
        # Run at half its pixels, at 1x: as large on the splash, which has them all
        self.assertEqual(self.screen(mac, [{"name": "eDP-1", "width": 1728, "height": 1117, "scale": 1.0}]), "3456 2234 2")
        self.assertEqual(self.screen({"DP-1": (["3840x2160"], 60)},
                                     [{"name": "DP-1", "width": 3840, "height": 2160, "scale": 1.5}]), "3840 2160 1.5")

    def test_the_laptops_own_screen_first(self):
        both = {"DP-1": (["1920x1080"], 60), "eDP-1": (["3456x2234"], None)}
        external = {"name": "DP-1", "width": 1920, "height": 1080, "scale": 1.0, "focused": True}
        own = {"name": "eDP-1", "width": 3456, "height": 2234, "scale": 2.0, "focused": False}
        self.assertEqual(self.screen(both, [external, own]), "3456 2234 2")
        self.assertEqual(self.screen(both, [external]), "3456 2234 2")      # its lid closed: the desktop has it no more

    def test_the_focused_of_a_desktops_screens(self):
        two = {"DP-1": (["1920x1080"], 60), "DP-2": (["3840x2160"], 60)}
        ms = [{"name": "DP-1", "width": 1920, "height": 1080, "scale": 1.0, "focused": False},
              {"name": "DP-2", "width": 3840, "height": 2160, "scale": 2.0, "focused": True}]
        self.assertEqual(self.screen(two, ms), "3840 2160 2")

    def test_without_a_desktop(self):
        self.assertEqual(self.screen({"eDP-1": (["3456x2234"], None)}), "3456 2234 2")
        self.assertEqual(self.screen({"eDP-1": (["1920x1200"], 30)}), "1920 1200 1.5")    # 14", 162 dpi
        self.assertEqual(self.screen({"HDMI-A-1": (["1920x1080"], 60)}), "1920 1080 1")
        self.assertEqual(self.screen({"DP-1": (["3840x2160"], 60)}), "3840 2160 1.5")
        self.assertEqual(self.screen({"eDP-1": (["2880x1800"], 30)}), "2880 1800 2")
        self.assertEqual(self.screen({}), "1920 1080 1")
        self.assertEqual(self.screen({"HDMI-A-1": ([], None)}), "1920 1080 1")     # connected, without a mode yet


if __name__ == "__main__":
    unittest.main()

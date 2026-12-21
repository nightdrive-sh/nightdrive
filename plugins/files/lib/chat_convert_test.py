#!/usr/bin/env python3
"""Files' Claude converts pictures (#5169): "convert these to JPG and trash the HEICs" is one proposal, Files' own
converter (convert.py) writes each JPG upright with its EXIF date and the original's modified time, and only then
trashes its original; a JPG already by that name is skipped and told, its original kept; Undo removes the new files
and puts the originals back. The home is chat_fixture.py's, made up and thrown away; its HEICs are heif_sample.py's."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chat_fixture as fx  # noqa: E402

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    FORMATS = {f.get_name(): f.is_writable() for f in GdkPixbuf.Pixbuf.get_formats()}
except (ImportError, ValueError):
    GdkPixbuf, FORMATS = None, {}


def x265():
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    return "libx265" in r.stdout


def round_trip():
    """glycin's loaders write and read an AVIF here: they run in a bubblewrap sandbox, which a container may refuse"""
    if not (FORMATS.get("avif") and FORMATS.get("webp")):
        return False
    with tempfile.TemporaryDirectory() as tmp:
        try:
            pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 8, 8)
            pb.fill(0xFFFFFFFF)
            pb.savev(f"{tmp}/a.avif", "avif", [], [])
            return GdkPixbuf.Pixbuf.new_from_file(f"{tmp}/a.avif").get_width() == 8
        except Exception:      # noqa: BLE001
            return False


HEIC = "heic" in FORMATS and x265()
CAN = bool(shutil.which("exiv2")) and round_trip()


def taken(path):
    out = subprocess.run(["exiv2", "-q", "-K", "Exif.Photo.DateTimeOriginal", "-K", "Exif.Image.Orientation", "-Pv",
                          "--", str(path)], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout
    return out.split()


@unittest.skipUnless(CAN, "needs exiv2 and GdkPixbuf's glycin loaders for AVIF and WebP (glycin-loaders, bubblewrap)")
class Convert(unittest.TestCase):
    heic = HEIC

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="files-convert-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        fx.build(self.home)
        self.dl = self.home / "Downloads"
        self.answer = fx.convert_plan(self.home, self.heic)
        [self.offer] = fx.run(self.home, "offers")["offers"]

    def originals(self):
        return sorted(p.name for p in self.dl.iterdir() if p.suffix in (".heic", ".avif", ".webp"))

    def trashed(self):
        t = self.home / ".local/share/Trash/files"
        return sorted(os.listdir(t)) if t.is_dir() else []

    def test_one_proposal_with_the_taken_name_skipped(self):
        items = self.offer["items"]
        converts = [i for i in items if i["action"] == "convert"]
        trashes = [i for i in items if i["action"] == "trash"]
        self.assertEqual(len(converts), len(trashes))
        # Each trash waits for the conversion of its own file
        by_n = {i["n"]: i for i in converts}
        self.assertTrue(all(by_n[t["after"]]["path"] == t["path"] for t in trashes))
        webp = next(i for i in converts if i["path"].endswith("IMG_0551.webp"))
        self.assertEqual(webp["state"], "skipped")
        self.assertIn("IMG_0551.jpg is there already", webp["why"])
        kept = next(t for t in trashes if t["after"] == webp["n"])
        self.assertEqual(kept["state"], "skipped")
        self.assertEqual([s["n"] for s in self.answer["skipped"]], sorted([webp["n"], kept["n"]]))
        # Nothing on the disk before the user's press
        self.assertFalse((self.dl / "IMG_0550.jpg").exists())

    def test_accept_all_converts_then_trashes_and_undo_brings_all_back(self):
        before = self.originals()
        old_jpg = (self.dl / "IMG_0551.jpg").read_bytes()
        mtime = (self.dl / "IMG_0550.avif").stat().st_mtime_ns
        result, out = fx.window(self.home, "offer-accept", self.offer["id"], "all", raw=True)
        self.assertNotIn("error", result)
        made = sorted(Path(p).name for p in result["converted"])
        self.assertEqual(made, sorted(n.rsplit(".", 1)[0] + ".jpg" for n in before if n != "IMG_0551.webp"))
        # The taken JPG and its WebP are left as they were
        self.assertEqual(self.originals(), ["IMG_0551.webp"])
        self.assertEqual((self.dl / "IMG_0551.jpg").read_bytes(), old_jpg)
        self.assertEqual(self.trashed(), sorted(n for n in before if n != "IMG_0551.webp"))
        self.assertEqual((self.dl / "IMG_0550.jpg").stat().st_mtime_ns, mtime)
        self.assertEqual([p["label"] for p in fx.progress(out)], ["Converting"] * len(made))
        for name in made:
            pb = GdkPixbuf.Pixbuf.new_from_file(str(self.dl / name))
            self.assertEqual(pb.get_has_alpha(), False)
        if self.heic:
            for stem, date in fx.TAKEN.items():
                self.assertEqual(taken(self.dl / f"{stem}.jpg"), ["1"] + date.split(), stem)   # upright, its date
                # Upright: the turned ones (irot 90 and EXIF 6) are as tall as the others are wide
                pb = GdkPixbuf.Pixbuf.new_from_file(str(self.dl / f"{stem}.jpg"))
                self.assertEqual((pb.get_width(), pb.get_height()), (240, 320) if stem in ("IMG_0547", "IMG_0549")
                                 else (320, 240), stem)
        back = fx.window(self.home, *result["undo"])
        self.assertEqual(back["left"], [])
        self.assertEqual(self.originals(), before)
        self.assertEqual(self.trashed(), [])
        self.assertEqual(sorted(p.name for p in self.dl.glob("*.jpg")), ["IMG_0551.jpg"])

    def test_an_original_waits_for_its_conversion(self):
        items = self.offer["items"]
        trash = next(i for i in items if i["action"] == "trash" and i["state"] == "open")
        r = fx.window(self.home, "offer-accept", self.offer["id"], str(trash["n"]))
        self.assertIn("isn't made", r["error"])
        self.assertTrue(Path(trash["path"]).exists())
        # Accepting the conversion and its trash together (the card's row) makes both, in that order
        r = fx.window(self.home, "offer-accept", self.offer["id"], f"{trash['after']},{trash['n']}")
        self.assertEqual(r["accepted"], 2)
        self.assertFalse(Path(trash["path"]).exists())
        self.assertTrue(Path(trash["path"]).with_suffix(".jpg").exists())

    def test_a_dropped_conversion_keeps_its_original(self):
        conv = next(i for i in self.offer["items"] if i["action"] == "convert" and i["state"] == "open")
        fx.run(self.home, "drop", self.offer["id"], str(conv["n"]))
        offers = fx.run(self.home, "offers")["offers"]
        if not self.heic:
            # Without the HEICs (no libx265, as in CI) the AVIF's was the one conversion open, the WebP's skipped for
            # the JPG by its name: its trash dropped with it, nothing waits and the offer closes (#5632)
            self.assertEqual(offers, [], "the trash went with its conversion")
        else:
            [o] = offers
            states = {i["n"]: i["state"] for i in o["items"]}
            dep = next(i for i in o["items"] if i.get("after") == conv["n"])
            self.assertEqual((states[conv["n"]], states[dep["n"]]), ("dropped", "dropped"))
            fx.window(self.home, "offer-accept", o["id"], "all")
        self.assertTrue(Path(conv["path"]).exists())
        self.assertFalse(Path(conv["path"]).with_suffix(".jpg").exists())

    def test_a_picture_that_fails_is_named_and_the_rest_go_on(self):
        bad = next(i for i in self.offer["items"] if i["action"] == "convert" and i["path"].endswith(".avif"))
        # Broken after the proposal, the same size and time so only its reading can tell
        st = os.stat(bad["path"])
        Path(bad["path"]).write_bytes(b"\0" * st.st_size)
        os.utime(bad["path"], ns=(st.st_atime_ns, st.st_mtime_ns))
        r = fx.window(self.home, "offer-accept", self.offer["id"], "all")
        self.assertEqual([f["from"].rsplit("/", 1)[-1] for f in r["failed"]][:1], ["IMG_0550.avif"])
        self.assertTrue(Path(bad["path"]).exists(), "its original stays: no JPG was made")
        self.assertFalse(Path(bad["path"]).with_suffix(".jpg").exists())
        self.assertFalse([p for p in self.dl.iterdir() if p.name.endswith(".part")])

    def test_the_progress_counts_a_failed_picture_too(self):
        bad = next(i for i in self.offer["items"] if i["action"] == "convert" and i["path"].endswith(".avif"))
        st = os.stat(bad["path"])
        Path(bad["path"]).write_bytes(b"\0" * st.st_size)
        os.utime(bad["path"], ns=(st.st_atime_ns, st.st_mtime_ns))
        _, out = fx.window(self.home, "offer-accept", self.offer["id"], "all", raw=True)
        steps = [p["progress"] for p in fx.progress(out)]
        self.assertEqual(steps, list(range(len(steps))))

    def test_a_private_picture_stays_private(self):
        conv = next(i for i in self.offer["items"] if i["action"] == "convert" and i["state"] == "open")
        os.chmod(conv["path"], 0o600)
        fx.window(self.home, "offer-accept", self.offer["id"], str(conv["n"]))
        self.assertEqual(os.stat(Path(conv["path"]).with_suffix(".jpg")).st_mode & 0o777, 0o600)

    @unittest.skipUnless(shutil.which("magick"), "needs ImageMagick to make a TIFF of two pages and an animated WebP")
    def test_only_a_first_page_or_frame_is_never_converted(self):
        tmp = self.home / "Downloads"
        for colour in ("red", "blue"):
            subprocess.run(["magick", "-size", "40x30", f"xc:{colour}", "-type", "TrueColor",
                            str(tmp / f"{colour}.png")], check=True, stdin=subprocess.DEVNULL)
        subprocess.run(["magick", str(tmp / "red.png"), str(tmp / "blue.png"), str(tmp / "scan.tiff")], check=True,
                       stdin=subprocess.DEVNULL)
        subprocess.run(["magick", "-delay", "20", str(tmp / "red.png"), str(tmp / "blue.png"), str(tmp / "anim.webp")],
                       check=True, stdin=subprocess.DEVNULL)
        fx.run(self.home, "list", stdin={"folder": str(tmp)})
        both = [str(tmp / "scan.tiff"), str(tmp / "anim.webp")]
        p = fx.run(self.home, "propose", stdin={"changes": [{"action": "convert", "paths": both, "to": "jpg"},
                                                            {"action": "trash", "paths": both}]})
        r = fx.window(self.home, "offer-accept", p["proposal"], "all")
        whys = sorted(f["why"] for f in r["failed"])
        self.assertTrue(any("2 pages" in w for w in whys), whys)
        self.assertTrue(any("animated" in w for w in whys), whys)
        for path in both:
            self.assertTrue(Path(path).exists(), "kept: none of it was converted")
            self.assertFalse(Path(path).with_suffix(".jpg").exists())

    def test_undo_leaves_a_jpg_changed_since(self):
        r = fx.window(self.home, "offer-accept", self.offer["id"], "all")
        jpg = self.dl / "IMG_0550.jpg"
        jpg.write_bytes(b"the user's own edit")
        back = fx.window(self.home, *r["undo"])
        self.assertEqual(back["left"], ["IMG_0550.jpg"])
        self.assertEqual(jpg.read_bytes(), b"the user's own edit")

    def test_what_is_refused(self):
        def fails(change):
            with self.assertRaises(RuntimeError) as hit:
                fx.run(self.home, "propose", stdin={"changes": [change]})
            return str(hit.exception)
        fx.run(self.home, "list", stdin={"folder": str(self.dl)})
        self.assertIn("isn't a picture", fails({"action": "convert", "path": str(self.dl / "receipt-ferry.txt"),
                                                 "to": "jpg"}))
        self.assertIn("converts to jpg or png", fails({"action": "convert", "path": str(self.dl / "IMG_0550.avif"),
                                                        "to": "gif"}))
        self.assertIn("is a JPG already", fails({"action": "convert", "path": str(self.dl / "IMG_0551.jpg"),
                                                  "to": "jpg"}))
        self.assertIn("Every new name is taken", fails({"action": "convert", "path": str(self.dl / "IMG_0551.webp"),
                                                         "to": "jpg"}))


if __name__ == "__main__":
    unittest.main()

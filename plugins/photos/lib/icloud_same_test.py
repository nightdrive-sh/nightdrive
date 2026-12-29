"""Photos an earlier tool brought from iCloud, whose files differ a little from iCloud's: known to be here, while an edit made since comes
(lib/icloud/here.py, same.py; #6279)"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import thumbs  # noqa: E402
from cloud import state  # noqa: E402
from icloud_case import HEIC, JPEG, Case, at  # noqa: E402

NEF, TAKEN, MONTH = "com.nikon.raw-image", at("2027-01-10 12:00"), "iCloud/2027/01"

try:
    P = thumbs._pixbuf()
except Exception:       # the skip says it
    P = None


def drawn(quality=95, spot=0, size=(4000, 3000), more=0):
    """A picture's JPEG; spot: with a small thing painted over, as much brighter; more: all of it brighter"""
    pb = P.Pixbuf.new(P.Colorspace.RGB, False, 8, *size)
    for n in range(12):
        pb.new_subpixbuf(n * 330, 0, 370, size[1]).fill((n * 20 + more << 24) + (120 + more << 16) + (230 - n * 20 + more << 8))
    if spot:
        pb.new_subpixbuf(1710, 1400, 24, 24).fill((100 + spot << 24) + (120 + spot << 16) + (130 + spot << 8))
    return bytes(pb.save_to_bufferv("jpeg", ["quality"], [str(quality)])[1])


class Retold(Case):
    """By size: the date written into a file laid its EXIF out anew"""

    def raw(self, less, mtime=TAKEN, folder=MONTH, name="DSC_1.NEF"):
        self.begin()
        self.add(f"{MONTH}/DSC_1.JPG", b"its jpeg", TAKEN)
        self.add(f"{folder}/{name}", b"r" * (20000 - less), mtime)
        self.icloud.add("DSC_1.JPG", parts={"original": (JPEG, b"its jpeg"), "raw": (NEF, b"R" * 20000)})
        return self.fetch()

    def test_a_raw_in_capitals(self):
        got = self.raw(138)
        self.assertEqual((got["photos"], got["known"]), (0, 1))
        self.assertEqual(sorted(self.rows().values()), ["dated", "here"])
        self.assertEqual(self.fetch()["photos"], 0)

    def test_a_raw_moved_or_in_the_trash(self):
        self.assertEqual(self.raw(138, folder=".photos-trash/files")["photos"], 0)
        self.assertEqual(sorted(self.rows().values()), ["here", "trash"])

    def test_another_raw_of_the_name_comes(self):
        self.assertEqual(self.raw(5000)["photos"], 1)       # by its size

    def test_another_raw_of_another_time_comes(self):
        self.assertEqual(self.raw(138, TAKEN - 60)["photos"], 1)

    def edit(self, here, there):
        self.begin()
        self.add(f"{MONTH}/IMG_1.JPG", b"still", TAKEN)
        self.add(f"{MONTH}/IMG_1_edited.jpeg", here, TAKEN)
        id = self.icloud.add("IMG_1.JPG", parts={"original": (JPEG, b"still"), "edited": (JPEG, there)})
        return id, self.fetch()

    def test_an_edit_two_bytes_off(self):
        id, got = self.edit(b"e" * 3000, b"E" * 3002)
        self.assertEqual((got["photos"], self.icloud.fetched()), (0, []))
        self.icloud.put(id, "edited", JPEG, b"n" * 3001)        # edited on the phone since: known now, so nothing near is taken for it
        self.assertEqual(self.fetch()["photos"], 1)
        self.assertIn(f"{MONTH}/IMG_1_edited_2.jpeg", self.files())

    def test_an_edit_of_another_size_comes(self):
        self.assertEqual(self.edit(b"e" * 3000, b"E" * 3017)[1]["photos"], 1)

    def test_only_in_photos_cloud(self):
        self.begin()
        self.icloud.add("DSC_1.JPG", parts={"original": (JPEG, b"its jpeg"), "raw": (NEF, b"R" * 20000)})
        self.icloud.add("DSC_2.JPG", parts={"original": (JPEG, b"another"), "raw": (NEF, b"R" * 20001)})
        row = lambda size, s: mock.Mock(here=0, size=size, mtime=int((TAKEN + s) * 1e9))         # noqa: E731
        st = mock.MagicMock()
        st.__enter__.return_value.rows.return_value = {f"{MONTH}/DSC_1.JPG": row(8, 0), f"{MONTH}/DSC_1.NEF": row(19900, 0),
                                                       f"{MONTH}/DSC_2.JPG": row(7, 0), f"{MONTH}/DSC_2.NEF": row(19900, 99)}
        st.__enter__.return_value.place = lambda p: p
        with mock.patch("icloud.here.cloud.get", return_value={"id": "x"}), mock.patch.object(state, "beside", return_value=st):
            got = self.fetch()
        self.assertEqual((got["photos"], got["known"]), (1, 1))


@unittest.skipUnless(P, "no GdkPixbuf")
class Compared(Case):
    """By the picture: iCloud's HEIC of an edit that is a JPEG here, though named .heic"""

    def edit(self, here, there, folder=MONTH):
        self.begin()
        self.add(f"{MONTH}/IMG_1.HEIC", b"still", TAKEN)
        self.add(f"{folder}/IMG_1_edited.heic", here, TAKEN)
        return self.icloud.add("IMG_1.HEIC", parts={"original": (HEIC, b"still"), "edited": (HEIC, there)})

    def test_the_same_picture_isnt_put_beside(self):
        id = self.edit(drawn(95), drawn(80))
        dry = self.fetch("--dry-run")
        self.assertEqual([(f["file"], f["compare"]) for f in dry["files"]], [(f"{MONTH}/IMG_1_edited.heic", True)])
        got = self.fetch()
        self.assertEqual((got["photos"], got["bytes"], got["known"], got["failed"]), (0, 0, 1, []))
        self.assertEqual(self.files(), [f"{MONTH}/IMG_1.HEIC", f"{MONTH}/IMG_1_edited.heic"])
        self.assertEqual(self.icloud.fetched(), [(id, "edited")])
        self.assertEqual((self.fetch()["photos"], self.icloud.fetched()), (0, []))      # once is enough
        self.icloud.put(id, "edited", HEIC, drawn(80, spot=20))
        self.assertEqual(self.fetch()["photos"], 1)

    def test_an_edit_made_since_comes(self):
        for there in (drawn(90, spot=12), drawn(90, more=1), drawn(90, size=(4000, 2990)), b"can't be drawn"):
            with self.subTest(len(there)):
                self.setUp()
                id = self.edit(drawn(95), there)
                self.assertEqual(self.fetch()["photos"], 1)
                self.assertEqual(self.tree()[f"{MONTH}/IMG_1_{id[:8]}_edited.heic"], there)

    def test_one_in_the_trash_is_compared_too(self):
        self.edit(drawn(95), drawn(80), ".photos-trash/files")
        self.assertEqual(self.fetch()["photos"], 0)
        self.assertEqual(sorted(self.rows().values()), ["here", "trash"])

    def test_one_that_is_a_heic_here_isnt_taken_for_it(self):
        self.edit(b"\0\0\0\x18ftypheic", drawn(80))
        self.assertEqual([f["compare"] for f in self.fetch("--dry-run")["files"]], [False])
        self.assertEqual(self.fetch()["photos"], 1)


if __name__ == "__main__":
    unittest.main()

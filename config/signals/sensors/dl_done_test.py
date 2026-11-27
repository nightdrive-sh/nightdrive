"""dl_done.py: when a download is done, from made-up inotify events and a clock of the test's own."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dl_done as d  # noqa: E402


class DoneTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.t = 100.0
        self.sent = []
        self.dl = d.Downloads(self.dir, lambda t, data: self.sent.append((t, data["name"], data["size"])),
                              now=lambda: self.t)

    def write(self, name, data=b"x" * 10):
        with open(os.path.join(self.dir, name), "wb") as f:
            f.write(data)

    def rename(self, src, dst, cookie=7):
        os.rename(os.path.join(self.dir, src), os.path.join(self.dir, dst))
        self.dl.event(src, d.IN_MOVED_FROM, cookie)
        self.dl.event(dst, d.IN_MOVED_TO, cookie)

    def wait(self, s=d.QUIET_S):
        self.t += s
        self.dl.tick()

    def test_a_browsers_rename_is_done_at_once(self):
        self.write("x1.pdf.part")
        self.dl.event("x1.pdf.part", d.IN_CLOSE_WRITE)
        self.rename("x1.pdf.part", "report.pdf")
        self.assertEqual(self.sent, [("download.done", "report.pdf", 10)])
        self.wait()
        self.assertEqual(len(self.sent), 1)

    def test_firefoxs_empty_placeholder_isnt_a_download(self):
        self.write("report.pdf", b"")
        self.dl.event("report.pdf", d.IN_CLOSE_WRITE)
        self.write("report.pdf.part")
        self.wait()
        self.assertEqual(self.sent, [])
        os.remove(os.path.join(self.dir, "report.pdf"))
        self.rename("report.pdf.part", "report.pdf")
        self.assertEqual(self.sent, [("download.done", "report.pdf", 10)])

    def test_a_placeholder_with_content_waits_for_its_part(self):
        self.write("a.zip", b"old")
        self.write("a.zip.part")
        self.dl.event("a.zip", d.IN_CLOSE_WRITE)
        self.wait()
        self.assertEqual(self.sent, [])

    def test_chromes_hidden_then_crdownload_then_real(self):
        self.write(".com.google.Chrome.abc")
        self.dl.event(".com.google.Chrome.abc", d.IN_CLOSE_WRITE)
        self.rename(".com.google.Chrome.abc", "Unconfirmed 1.crdownload", 1)
        self.wait()
        self.assertEqual(self.sent, [])
        self.rename("Unconfirmed 1.crdownload", "photo.jpg", 2)
        self.assertEqual(self.sent, [("download.done", "photo.jpg", 10)])

    def test_written_straight_waits_until_quiet(self):
        self.write("wget.iso")
        self.dl.event("wget.iso", d.IN_CLOSE_WRITE)
        self.assertEqual(self.dl.due(), 100.0 + d.QUIET_S)
        self.wait(1)
        self.dl.event("wget.iso", d.IN_MODIFY)       # opened again and written: wait on
        self.wait(1.5)
        self.assertEqual(self.sent, [])
        self.wait(0.5)
        self.assertEqual(self.sent, [("download.done", "wget.iso", 10)])
        self.assertIsNone(self.dl.due())

    def test_a_write_without_a_close_isnt_waited_for(self):
        self.write("live.log")
        self.dl.event("live.log", d.IN_MODIFY)
        self.assertIsNone(self.dl.due())

    def test_renamed_by_hand_inside_the_folder_isnt_a_download(self):
        self.write("a.txt")
        self.rename("a.txt", "b.txt")
        self.wait()
        self.assertEqual(self.sent, [])

    def test_moved_in_from_elsewhere_counts_once_quiet(self):
        self.write("in.mp3")
        self.dl.event("in.mp3", d.IN_MOVED_TO, 99)
        self.assertEqual(self.sent, [])
        self.wait()
        self.assertEqual(self.sent, [("download.done", "in.mp3", 10)])

    def test_the_same_file_is_told_once_and_a_new_one_again(self):
        self.write("a.bin")
        self.dl.event("a.bin", d.IN_CLOSE_WRITE)
        self.wait()
        self.dl.event("a.bin", d.IN_CLOSE_WRITE)    # closed again, unchanged (an app reading it with O_RDWR)
        self.wait()
        self.assertEqual(len(self.sent), 1)
        self.write("a.bin", b"y" * 20)
        self.dl.event("a.bin", d.IN_CLOSE_WRITE)
        self.wait()
        self.assertEqual(self.sent[-1], ("download.done", "a.bin", 20))

    def test_deleted_before_quiet_sends_nothing(self):
        self.write("tmp.bin")
        self.dl.event("tmp.bin", d.IN_CLOSE_WRITE)
        os.remove(os.path.join(self.dir, "tmp.bin"))
        self.dl.event("tmp.bin", d.IN_DELETE)
        self.wait()
        self.assertEqual(self.sent, [])

    def test_folders_and_temporaries_are_never_downloads(self):
        os.mkdir(os.path.join(self.dir, "unzipped"))
        self.dl.event("unzipped", d.IN_MOVED_TO | d.IN_ISDIR, 5)
        for n in ("x.part", "y.crdownload", ".hidden", "z.TMP"):
            self.write(n)
            self.dl.event(n, d.IN_CLOSE_WRITE)
        self.wait()
        self.assertEqual(self.sent, [])

    def test_data_has_the_path_and_type(self):
        got = []
        dl = d.Downloads(self.dir, lambda t, data: got.append(data), now=lambda: self.t)
        self.write("r.pdf.part")
        os.rename(os.path.join(self.dir, "r.pdf.part"), os.path.join(self.dir, "r.pdf"))
        dl.event("r.pdf.part", d.IN_MOVED_FROM, 3)
        dl.event("r.pdf", d.IN_MOVED_TO, 3)
        self.assertEqual(got, [{"path": os.path.join(self.dir, "r.pdf"), "name": "r.pdf", "size": 10,
                                "mime": "application/pdf"}])


if __name__ == "__main__":
    unittest.main()

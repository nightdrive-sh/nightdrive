"""trash_signal.py: files.trashed's data from a trash result."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trash_signal  # noqa: E402


class TrashSignalTest(unittest.TestCase):
    def test_one_folder(self):
        d = trash_signal.data(["/h/Downloads/a.zip", "/h/Downloads/b.pdf"], {"trashed": ["1", "2"],
                                                                            "names": ["a.zip", "b.pdf"]})
        self.assertEqual(d, {"count": 2, "names": ["a.zip", "b.pdf"], "folder": "/h/Downloads"})

    def test_partial_and_many_folders(self):
        d = trash_signal.data(["/h/a/x", "/h/b/y", "/h/c/z"], {"trashed": ["1", "2"], "names": ["x", "y"],
                                                                "error": "z can't"})
        self.assertEqual((d["count"], d["folder"]), (2, ""))
        names = [f"f{i}" for i in range(15)]
        d = trash_signal.data([f"/h/{n}" for n in names], {"trashed": names, "names": names})
        self.assertEqual((d["count"], len(d["names"])), (15, trash_signal.NAMES_MAX))

    def test_nothing_went(self):
        self.assertIsNone(trash_signal.data(["/h/x"], {"trashed": [], "names": []}))


if __name__ == "__main__":
    unittest.main()

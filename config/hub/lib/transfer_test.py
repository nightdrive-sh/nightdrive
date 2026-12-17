"""Big uploads' answers (transfer.py): a commit the Hub refuses for its hash is a file changed while it was sent, one it
refuses for the path (path_clash) is the Hub's refusal, said in the status (#4685).

    .github/ci/check.py --test config/hub/lib/transfer_test.py
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import transfer  # noqa: E402


class Hub:
    """Takes an upload whole, and answers its commit with `refuse` (a HubError)."""
    chunk = 1 << 20

    def __init__(self, refuse):
        self.refuse = refuse

    def upload_start(self, collection, path, hash_, size):
        return {"upload": "u1", "received": size, "chunk": self.chunk}

    def upload_commit(self, up, base):
        raise self.refuse


class UploadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.full = os.path.join(self.tmp.name, "a.wav")
        with open(self.full, "wb") as f:
            f.write(b"x" * 10)

    def tearDown(self):
        self.tmp.cleanup()

    def upload(self, refuse):
        return transfer.upload(Hub(refuse), "recorder", "a.wav", self.full, 0, "h")

    def test_not_its_hash_is_a_change(self):
        with self.assertRaises(transfer.Changed):
            self.upload(hubclient.HubError(400, "bad_request", "Not the upload's hash or size"))

    def test_a_path_clash_is_the_hubs_refusal(self):
        with self.assertRaises(hubclient.HubError) as e:
            self.upload(hubclient.HubError(400, "path_clash", "A folder of that name"))
        self.assertEqual(e.exception.code, "path_clash")


if __name__ == "__main__":
    unittest.main()

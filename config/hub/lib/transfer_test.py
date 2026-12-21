"""Big uploads' answers (transfer.py): a commit the Hub refuses for its hash is a file changed while it was sent, one it
refuses for the path (path_clash) is the Hub's refusal, said in the status (#4685). A `received` that doesn't go
forward or is past the file's size is the Hub's error, never a loop (#5622).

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


class FileCase(unittest.TestCase):
    """A 10-byte file to upload."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.full = os.path.join(self.tmp.name, "a.wav")
        with open(self.full, "wb") as f:
            f.write(b"x" * 10)

    def tearDown(self):
        self.tmp.cleanup()


class UploadTest(FileCase):
    def upload(self, refuse):
        return transfer.upload(Hub(refuse), "recorder", "a.wav", self.full, 0, "h")

    def test_not_its_hash_is_a_change(self):
        with self.assertRaises(transfer.Changed):
            self.upload(hubclient.HubError(400, "bad_request", "Not the upload's hash or size"))

    def test_a_path_clash_is_the_hubs_refusal(self):
        with self.assertRaises(hubclient.HubError) as e:
            self.upload(hubclient.HubError(400, "path_clash", "A folder of that name"))
        self.assertEqual(e.exception.code, "path_clash")


class Backwards:
    """A Hub whose pieces' answers are `answers` in turn (the last one again): a `received` that doesn't go forward.
    Stops a client that would loop for ever after `most` pieces (#5622)."""
    chunk = 4

    def __init__(self, answers, start=0, most=50):
        self.answers, self.start, self.most, self.pieces = answers, start, most, 0

    def upload_start(self, collection, path, hash_, size):
        return {"upload": "u1", "received": self.start, "chunk": self.chunk}

    def upload_piece(self, up, offset, data):
        self.pieces += 1
        if self.pieces > self.most:
            raise AssertionError("looped")
        a = self.answers[min(self.pieces, len(self.answers)) - 1]
        return a(offset) if callable(a) else a

    def upload_commit(self, up, base):
        return {"version": 1}


class ReceivedTest(FileCase):
    def upload_to(self, hub):
        return transfer.upload(hub, "recorder", "a.wav", self.full, 0, "h")

    def assertRefused(self, hub):
        with self.assertRaises(hubclient.HubError) as e:
            self.upload_to(hub)
        self.assertEqual(e.exception.code, "protocol")

    def test_a_received_that_stays_behind_is_an_error_not_a_loop(self):
        self.assertRefused(Backwards([0]))
        self.assertRefused(Backwards([4, 2]))
        self.assertRefused(Backwards([lambda sent: sent + 1]))      # a byte forward per piece: 10^8 pieces for 100 MiB

    def test_a_received_past_the_size_is_an_error(self):
        self.assertRefused(Backwards([11]))
        self.assertRefused(Backwards([4], start=99))
        self.assertRefused(Backwards(["4"]))

    def test_a_few_rewinds_go_on_from_the_hubs_bytes(self):
        # A 409's received: the Hub has fewer bytes than sent; going on from there is the protocol's way
        hub = Backwards([4, 0, 4, 8, 10])
        self.assertEqual(self.upload_to(hub), {"version": 1})
        self.assertEqual(hub.pieces, 5)


if __name__ == "__main__":
    unittest.main()

"""ts_peers.py: tailscale.peer.online per peer, first values and changes, forgotten while Tailscale is stopped."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts_peers as T  # noqa: E402


def status(**online):
    return {"BackendState": "Running", "Peer": {
        k: {"DNSName": f"{k}.tail1.ts.net.", "HostName": "localhost" if k == "ipad" else k, "OS": "iOS" if k == "ipad"
            else "linux", "Online": v} for k, v in online.items()}}


class PeersTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.p = T.Peers(lambda t, d, k="event": self.sent.append((t, d, k)))

    def test_first_then_changes(self):
        self.p.update(status(ipad=True, dev=False))
        self.assertEqual(self.sent, [
            ("tailscale.peer.online", {"peer": "dev", "name": "dev", "os": "linux", "online": False}, "state"),
            ("tailscale.peer.online", {"peer": "ipad", "name": "localhost", "os": "iOS", "online": True}, "state")])
        self.sent.clear()
        self.p.update(status(ipad=True, dev=False))
        self.p.update(status(ipad=False, dev=False))
        self.assertEqual([(d["peer"], d["online"]) for _, d, _ in self.sent], [("ipad", False)])

    def test_stopped_forgets(self):
        self.p.update(status(dev=True))
        self.p.update({"BackendState": "Stopped"})
        self.p.update(status(dev=True))
        self.assertEqual(len(self.sent), 2)
        self.assertIsNone(T.peers(None))


if __name__ == "__main__":
    unittest.main()

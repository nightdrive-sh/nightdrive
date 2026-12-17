"""net_signals.py: the network's signals from NetworkManager's values."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import net_signals as N  # noqa: E402


class NetSignalsTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.n = N.NetSignals(lambda t, d, k="event": self.sent.append((t, d)), now=0)

    def topics(self):
        return [t for t, _ in self.sent]

    def test_start_says_only_the_state(self):
        self.n.step(0, True, "Home", "802-11-wireless", "Home", tunnels={"tailscale0": "tailscale"})
        self.assertEqual(self.sent, [("wifi.ssid", {"ssid": "Home"})])

    def test_up_at_once_down_after_hold(self):
        self.n.step(0, False)
        self.n.step(1, True, "Home", "802-11-wireless", "Home")
        self.assertEqual(self.sent[-1], ("network.up", {"name": "Home", "type": "wifi"}))
        due = self.n.step(2, False)
        self.assertEqual(due, 2 + N.HOLD)
        self.assertEqual(self.n.step(5), due)
        self.assertNotIn("network.down", self.topics())
        self.assertIsNone(self.n.step(due))
        self.assertEqual(self.sent[-1], ("network.down", {"name": "Home"}))

    def test_a_blip_says_nothing(self):
        self.n.step(0, True, "Office", "802-3-ethernet")
        self.n.step(1, False)
        self.n.step(3, True, "Office", "802-3-ethernet")
        self.n.step(30)
        self.assertEqual(self.topics(), ["wifi.ssid"])

    def test_sleep_and_grace(self):
        self.n.step(0, True, "Home", "802-11-wireless", "Home", tunnels={"tailscale0": "tailscale"})
        self.n.step(10, asleep=True)
        self.n.step(11, False)                       # asleep: nothing
        self.n.step(500, False, asleep=False)        # awake, not back yet: the grace
        self.n.step(520, True, "Home", "802-11-wireless", "Home", tunnels={"tailscale0": "tailscale"})
        self.n.step(600)
        # the Wi-Fi network is a state, true as it goes: none for the moment after waking
        self.assertEqual(self.sent, [("wifi.ssid", {"ssid": "Home"}), ("wifi.ssid", {"ssid": ""}),
                                     ("wifi.ssid", {"ssid": "Home"})])

    def test_tunnels_and_portal(self):
        self.n.step(0, True, "Hotel", "802-11-wireless", "Hotel")
        self.n.step(1, True, "Hotel", "802-11-wireless", "Hotel", portal_url="http://check")
        self.n.step(2, True, "Hotel", "802-11-wireless", "Hotel", portal_url="http://check")
        self.n.step(3, True, "Hotel", "802-11-wireless", "Hotel", tunnels={"Work": "vpn", "tailscale0": "tailscale"})
        self.n.step(4, True, "Hotel", "802-11-wireless", "Hotel", tunnels={"tailscale0": "tailscale"})
        self.n.step(20)
        self.assertEqual(self.sent[1:], [("network.portal", {"url": "http://check"}),
                                         ("vpn.up", {"name": "Work"}), ("tailscale.up", {"name": "tailscale0"}),
                                         ("vpn.down", {"name": "Work"})])

    def test_kind_of(self):
        self.assertEqual(N.kind_of("tun", "tailscale0"), "tailscale")
        self.assertEqual(N.kind_of("wireguard", "wg0"), "vpn")
        self.assertIsNone(N.kind_of("802-11-wireless", "wld0"))


if __name__ == "__main__":
    unittest.main()

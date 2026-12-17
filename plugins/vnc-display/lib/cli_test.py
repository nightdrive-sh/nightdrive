#!/usr/bin/env python3
"""bin/vnc-display in a throwaway HOME, with tailscale, hyprctl, systemctl and the network stubbed (#4808): the first
device ever added gets its display settings, list and qr work without Tailscale, add refuses before it writes
anything, the name companion is refused, and rename and remove carry the Displays window's arrangement along. Also
lib/keepalive.py on an accepted socket, and serve.py's gone() against hide()'s own late event.
Run it with `.github/ci/check.py --test plugins/vnc-display/lib/cli_test.py`."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CLI = HERE.parent / "bin" / "vnc-display"

# Stubs: TS=fail makes tailscale fail as when logged out, stopped or missing. systemctl keeps enabled units as files.
STUBS = {
    "tailscale": """#!/bin/bash
[[ ${TS:-} == fail ]] && { echo "Tailscale is stopped." >&2; exit 1; }
case $1 in
  ip) echo 100.64.0.5 ;;
  status) echo '{"BackendState":"Running","CurrentTailnet":{"MagicDNSEnabled":true},"Self":{"DNSName":"desk.tail.ts.net."}}' ;;
esac
""",
    "hyprctl": """#!/bin/bash
case "$*" in
  "-j monitors all"|"-j clients"|"-j workspaces") echo '[]' ;;
esac
""",
    "systemctl": """#!/bin/bash
d=$HOME/enabled; mkdir -p "$d"
args=(); for a in "$@"; do [[ $a == --* || $a == -q ]] || args+=("$a"); done
case ${args[0]:-} in
  enable) touch "$d/${args[1]}" ;;
  disable) rm -f "$d/${args[1]}" ;;
  is-enabled|is-active) [[ -e $d/${args[1]} ]] ;;
esac
""",
    "wayvnc": "#!/bin/bash\n",
    "ss": "#!/bin/bash\n",
    "ip": "#!/bin/bash\n",
    "nmcli": "#!/bin/bash\n",
    "qrencode": """#!/bin/bash
while (($#)); do [[ $1 == -o ]] && { o=$2; shift; }; last=$1; shift; done
echo "$last" > "$o"
""",
}


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Cli(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        stubs = self.home / "stubs"
        stubs.mkdir()
        for name, body in STUBS.items():
            (stubs / name).write_text(body)
            (stubs / name).chmod(0o755)
        conf = self.home / ".config/nightdrive/vnc-display"
        conf.mkdir(parents=True)
        (conf / "rsa_key.pem").write_text("")
        self.state = self.home / ".local/state/nightdrive/virtual-displays"
        self.arrangement = self.home / ".local/state/nightdrive/arrangement"
        self.env = {"HOME": str(self.home), "PATH": f"{stubs}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.home),
                    "LANG": "C.UTF-8"}

    def run_cli(self, *args, ts="ok"):
        return subprocess.run([str(CLI), *args], env={**self.env, "TS": ts}, capture_output=True, text=True, timeout=20)

    def ok(self, *args, ts="ok"):
        r = self.run_cli(*args, ts=ts)
        self.assertEqual(r.returncode, 0, f"vnc-display {' '.join(args)}: {r.stdout}{r.stderr}")
        return r.stdout

    def test_first_add_without_a_state_file(self):
        self.assertFalse(self.state.exists())
        self.ok("add", "ipad")
        lines = self.state.read_text().splitlines()
        self.assertTrue(lines[0].startswith("#"))
        self.assertEqual(lines[1:], ["HEADLESS-IPAD 2360x1640@60 2 beside 9"])
        self.assertIn("ipad is on, workspace 9", self.ok("show", "ipad"))
        self.assertIn("is to the left", self.ok("place", "ipad", "left"))

    def test_list_and_show_without_tailscale(self):
        self.ok("add", "ipad")
        devices = json.loads(self.ok("list", "--json", ts="fail"))
        self.assertEqual([(d["name"], d["workspace"], d["tailscale"]) for d in devices], [("ipad", 9, "")])
        self.assertIn("tailscale off:5900", self.ok("list", ts="fail"))
        self.assertIn("(Tailscale is off)", self.ok("show", "ipad", ts="fail"))
        self.assertEqual(json.loads(self.ok("show", "ipad", "--json", ts="fail"))["tailscale_ip"], "")

    def test_list_with_no_devices_and_no_state(self):
        self.assertEqual(json.loads(self.ok("list", "--json", ts="fail")), [])

    def test_add_without_tailscale(self):
        out = self.ok("add", "iphone", ts="fail")
        self.assertIn("Tailscale isn't connected", out)
        self.assertIn("HEADLESS-IPHONE", self.state.read_text())

    def test_qr(self):
        self.ok("add", "ipad")
        path = self.ok("qr", "ipad").strip()
        self.assertEqual(Path(path).read_text().strip(), "vnc://desk.tail.ts.net:5900")
        r = self.run_cli("qr", "ipad", ts="fail")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no address to show: Tailscale is off", r.stderr)

    def test_add_while_the_plugin_is_off_writes_nothing(self):
        off = self.home / ".local/state/nightdrive/plugins-off/vnc-display"
        off.parent.mkdir(parents=True)
        off.touch()
        r = self.run_cli("add", "ipad")
        self.assertEqual(r.returncode, 1)
        self.assertIn("plugin is turned off", r.stderr)
        self.assertFalse((self.home / ".config/nightdrive/vnc-display/ipad.conf").exists())
        self.assertFalse(self.state.exists())
        off.unlink()
        self.ok("add", "ipad")

    def test_companion_is_not_a_device_name(self):
        r = self.run_cli("add", "ipad", "companion")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Companion's own screen", r.stderr)
        self.ok("add", "ipad")
        r = self.run_cli("rename", "ipad", "companion")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Companion's own screen", r.stderr)

    def test_rename_and_remove_carry_the_arrangement(self):
        self.ok("add", "ipad")
        self.ok("add", "iphone")
        self.arrangement.write_text("main desc:LG 4K\n0 0 desc:LG 4K\n3840 120 HEADLESS-IPAD\naway HEADLESS-IPHONE\naway HEADLESS-TABLET\n")  # tablet: stale
        self.ok("rename", "ipad", "tablet")
        self.assertEqual(self.arrangement.read_text().splitlines(),
                         ["main desc:LG 4K", "0 0 desc:LG 4K", "3840 120 HEADLESS-TABLET", "away HEADLESS-IPHONE"])
        self.assertIn("HEADLESS-TABLET 2360x1640@60 2 beside 9", self.state.read_text())
        self.assertTrue((self.home / "enabled/nightdrive-vnc-display@tablet.service").exists())
        self.ok("remove", "tablet")
        self.ok("remove", "iphone")
        self.assertEqual(self.arrangement.read_text().splitlines(), ["main desc:LG 4K", "0 0 desc:LG 4K"])
        self.assertNotIn("HEADLESS", self.state.read_text())


class KeepAlive(unittest.TestCase):
    def test_accepted_socket(self):
        from keepalive import COUNT, IDLE, INTERVAL, keep_alive
        with socket.create_server(("127.0.0.1", 0)) as server, \
                socket.create_connection(server.getsockname()) as _peer:
            client, _ = server.accept()
            with client:
                keep_alive(client)
                self.assertEqual(client.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE), 1)
                if sys.platform.startswith("linux"):
                    self.assertEqual(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE), IDLE)
                    self.assertEqual(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL), INTERVAL)
                    self.assertEqual(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT), COUNT)
                    self.assertEqual(client.getsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT), 30000)

    def test_listener_sets_it(self):
        import listener as L
        lst = L.Listener("ipad", "tailscale", {"port": "0"}, True, "/nonexistent", "", 60, mock.Mock())
        lst.sock = mock.Mock()
        client = mock.Mock()
        lst.sock.accept.return_value = (client, ("100.64.0.9", 1234))
        lst.rate.allow.return_value = True
        with mock.patch.object(L, "allowed", return_value=True):
            self.assertIs(lst.accept(), client)
        self.assertIn(mock.call(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1), client.setsockopt.call_args_list)


class Gone(unittest.TestCase):
    def test_late_event_of_its_own_removal(self):
        import serve
        lines = [b"monitorremovedv2>>3,HEADLESS-IPAD,Headless", b"workspace>>1"]
        with mock.patch.object(serve, "outputs", return_value={"eDP-1", "HEADLESS-IPAD"}):
            self.assertFalse(serve.gone(lines, "HEADLESS-IPAD"))   # the reconnected device's new output is there
        with mock.patch.object(serve, "outputs", return_value={"eDP-1"}):
            self.assertTrue(serve.gone(lines, "HEADLESS-IPAD"))
            self.assertFalse(serve.gone([b"monitorremoved>>HEADLESS-IPHONE"], "HEADLESS-IPAD"))


if __name__ == "__main__":
    unittest.main()

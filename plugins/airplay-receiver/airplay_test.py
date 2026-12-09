"""airplay.active (#3772): `airplay-receiver follow` reads UxPlay's output as run does and tells a stream beginning and
ending, once each, to a fake `signals` command (NIGHTDRIVE_SIGNALS)."""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

CMD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin/airplay-receiver")


class Active(unittest.TestCase):
    def fake(self, tmp):
        """The fake signals command and qs in tmp: (the environment, the log of what was sent)."""
        log, sig = os.path.join(tmp, "sent"), os.path.join(tmp, "signals")
        with open(sig, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {log}\n')
        os.chmod(sig, 0o755)
        # A qs of its own: a device asking for the PIN opens the code dialog, never on the desktop from a test
        with open(os.path.join(tmp, "qs"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(tmp, "qs"), 0o755)
        return {**os.environ, "NIGHTDRIVE_SIGNALS": sig, "XDG_RUNTIME_DIR": tmp, "PATH": f"{tmp}:/usr/bin:/bin"}, log

    def follow(self, lines):
        tmp = tempfile.mkdtemp()
        try:
            env, log = self.fake(tmp)
            out = subprocess.run([CMD, "follow"], input="\n".join(lines) + "\n", capture_output=True, text=True,
                                 env=env, timeout=10).stdout
            self.assertEqual(out.splitlines(), lines, "UxPlay's lines pass on to the journal as they are")
            if not os.path.exists(log):
                return []
            with open(log) as f:
                return f.read().splitlines()
        finally:
            shutil.rmtree(tmp)

    def test_mirroring_session(self):
        sent = self.follow([
            "Accepted IPv4 client on socket 31, port 50001",
            "connection request from Jari's iPhone (iPhone15,2) with deviceID = AA:BB",
            "begin video stream wxh = 1170x2532; source 1170x2532",
            "begin video stream wxh = 2532x1170; source 2532x1170",
            "Open connections: 1",
            "Open connections: 0",
        ])
        self.assertEqual(sent, [
            "emit airplay.active --state --src airplay-receiver -q on:=true sender=Jari's iPhone",
            "emit airplay.active --state --src airplay-receiver -q on:=false sender=",
        ])

    def test_uxplay_gone_mid_stream(self):
        sent = self.follow(["connection request from Mac (Mac14,6) with deviceID = X", "start audio connection, format AAC"])
        self.assertEqual(len(sent), 2)
        self.assertTrue(sent[-1].endswith("on:=false sender="))

    def test_no_stream_no_signal(self):
        self.assertEqual(self.follow(["Accepted IPv4 client on socket 31, port 50001", "Connection closed on socket 31",
                                      "Open connections: 0"]), [])

    def test_stopped_mid_stream_says_off(self):
        # systemctl restart (watch_sleep, after every sleep) while a phone mirrors: TERM, not the end of UxPlay's output
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        env, log = self.fake(tmp)
        p = subprocess.Popen([CMD, "follow"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env, text=True)
        self.addCleanup(p.kill)
        p.stdin.write("connection request from Phone (iPhone15,2) with deviceID = X\nbegin video stream wxh = 1x1\n")
        p.stdin.flush()
        for _ in range(100):
            if os.path.exists(log):
                break
            time.sleep(0.05)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(timeout=10), 0)
        with open(log) as f:
            sent = f.read().splitlines()
        self.assertEqual([s.split()[-2] for s in sent], ["on:=true", "on:=false"])


if __name__ == "__main__":
    unittest.main()

"""airplay-check: which AirPlay outputs it connects to, and how often (#2529). Fake receivers on loopback addresses."""
import os
import random
import socket
import subprocess
import tempfile
import threading
import time
import unittest

CMD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "airplay-check")
OK, REFUSES = b"RTSP/1.0 200 OK\r\n\r\n", b"RTSP/1.0 403 Forbidden\r\n\r\n"


class Receiver:
    """Answers each connection with `answer` (b"" closes without one) and counts them. It reads only once, on purpose:
    a request sent in pieces is one that a hasty device cuts off (#4582)."""
    def __init__(self, port, answer):
        # An address of its own in 127/8: the port is fixed, and tests may run side by side
        self.ip = "127.%d.%d.%d" % tuple(random.randint(2, 250) for _ in range(3))
        self.answer, self.asked, self.requests = answer, 0, []
        self.sock = socket.create_server((self.ip, port))
        self.node = f"raop_sink.Some-Host.local.{self.ip}.{self.sock.getsockname()[1]}"
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            self.asked += 1
            with c:
                self.requests.append(c.recv(1024))
                c.sendall(self.answer)


class Check(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = tmp.name

    def receiver(self, port, answer):
        try:
            r = Receiver(port, answer)
        except OSError as e:
            self.skipTest(f"port {port} is taken on this machine ({e.strerror})")
        self.addCleanup(r.sock.close)
        return r

    def refused(self, *nodes):
        env = {"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": self.run_dir}
        return subprocess.run([CMD, "refused", *nodes], env=env, capture_output=True, text=True, timeout=20).stdout.split()

    def test_marks_the_one_that_refuses(self):
        tv, speaker = self.receiver(7000, REFUSES), self.receiver(7000, OK)
        self.assertEqual(self.refused("alsa_output.pci", tv.node, speaker.node), [tv.node])

    def test_sends_the_request_in_one_piece(self):
        tvs = [self.receiver(7000, REFUSES) for _ in range(8)]   # several: pieces may happen to arrive together
        self.assertEqual(self.refused(*(tv.node for tv in tvs)), [tv.node for tv in tvs])
        for tv in tvs:
            self.assertEqual(tv.requests, [b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n"])

    def test_never_connects_to_another_nightdrive(self):
        mac = self.receiver(0, OK)   # any port but 7000: its own, 50001, is taken where AirPlay Receiver runs
        self.assertEqual(self.refused(mac.node), [])
        time.sleep(0.2)
        self.assertEqual(mac.asked, 0)

    def test_menus_opened_again_dont_ask_again(self):
        tv, speaker = self.receiver(7000, REFUSES), self.receiver(7000, OK)
        for _ in range(3):
            self.assertEqual(self.refused(tv.node, speaker.node), [tv.node])
        self.assertEqual((tv.asked, speaker.asked), (1, 1))

    def test_asks_again_once_the_answer_is_old(self):
        tv = self.receiver(7000, REFUSES)
        self.refused(tv.node)
        old = time.time() - 700
        os.utime(os.path.join(self.run_dir, "nightdrive/airplay-check", tv.ip), (old, old))
        tv.answer = OK   # Apple fixed it
        self.assertEqual(self.refused(tv.node), [])
        self.assertEqual(tv.asked, 2)

    def test_no_answer_isnt_remembered(self):
        tv = self.receiver(7000, b"")
        self.assertEqual(self.refused(tv.node), [])
        tv.answer = REFUSES
        self.assertEqual(self.refused(tv.node), [tv.node])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""IRCnet's channel list as Find a channel reads it (#5198), against lines recorded from ircnet.tngnet.nl on 15.12.2026
and served from loopback: no network, no soju.

IRCnet's LIST says it is deprecated, and has channels named with text formatting codes: \\x1f (underline) is
whitespace to Python's str.split(), which once broke a whole list on one such name.
"""

import json
import os
import socket
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ircclient  # noqa: E402

SERVER = "ircnet.tngnet.nl"
# Recorded lines (the nickname replaced by {nick}), the odd ones kept as they came.
RECORDED = [
    ":{s} NOTICE {nick} :Usage of /list for listing all channels is deprecated. Please use \"/squery alis help\" instead.",
    ":{s} 322 {nick} #polska 459 :",
    ":{s} 322 {nick} #linux 138 :Linux-related chat and support | Speak ONLY English | Ask your question and be patient",
    ":{s} 322 {nick} +32x11-7/5-\x1f(3x12)\x1f\x034-33\x03=\x033?\x03 1 :",
    ":{s} 322 {nick} #suomifedi 9 :",
    ":{s} 322 {nick} #ubuntu-fi 4 :",
    ":{s} 322 {nick} #Jyväskylä 3 :",
    ":{s} 322 {nick} #broken notanumber :a line that isn't one costs only itself",
    ":{s} 323 {nick} :End of LIST",
]


def fake_ircnet():
    """A one-connection server on loopback that welcomes, then answers LIST with the recorded lines."""
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        conn, _ = srv.accept()
        f = conn.makefile("rb")
        nick = "*"
        for raw in f:
            words = raw.decode().split()
            if words[0] == "NICK":
                nick = words[1]
            elif words[0] == "USER":
                conn.sendall(f":{SERVER} 001 {nick} :Welcome\r\n:{SERVER} 376 {nick} :End of MOTD command.\r\n"
                             .encode())
            elif words[0] == "LIST":
                conn.sendall("".join(line.format(s=SERVER, nick=nick) + "\r\n" for line in RECORDED).encode())
            elif words[0] == "QUIT":
                break
        conn.close()
        srv.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


class ParseTest(unittest.TestCase):
    def test_only_a_space_separates_parameters(self):
        m = ircclient.parse(":s 322 me +a\x1fb\x1f 1 :topic")
        self.assertEqual(m.params, ["me", "+a\x1fb\x1f", "1", "topic"])

    def test_double_spaces_make_no_empty_parameter(self):
        self.assertEqual(ircclient.parse(":s  PRIVMSG  #c  :hi there").params, ["#c", "hi there"])


class IRCnetListTest(unittest.TestCase):
    def test_whole_list_with_odd_names(self):
        chans, notes = ircclient.list_direct("127.0.0.1", fake_ircnet(), tls=False, timeout=10)
        names = [c["name"] for c in chans]
        self.assertEqual(names[:2], ["#polska", "#linux"])           # biggest first
        self.assertIn("#suomifedi", names)
        self.assertIn("#Jyväskylä", names)
        self.assertIn("+32x11-7/5-\x1f(3x12)\x1f\x034-33\x03=\x033?\x03", names)
        self.assertNotIn("#broken", names)
        self.assertTrue(any("deprecated" in n for n in notes))

    def test_networks_json_has_ircnet_with_tls(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "networks.json")) as f:
            n = json.load(f)["networks"]["ircnet"]
        self.assertEqual((n["name"], n["port"], n["tls"]), ("IRCnet", 6697, True))
        self.assertEqual(n["reserve"]["how"], "none")


if __name__ == "__main__":
    unittest.main()

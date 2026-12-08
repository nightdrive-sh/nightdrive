#!/usr/bin/env python3
"""Whose address a session on another computer asks to open (#4644, remote_address.py): `.github/ci/check.py --test
plugins/tasks/lib/remote_address_test.py`. Every spelling of localhost is the host's, what a browser might read
otherwise is refused, an Allow is for one host's port alone, and a name that means this computer isn't opened."""
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import remote_address  # noqa: E402


def plain(url):
    """windows.site for an address with nothing to ask about each time"""
    return "first " + url.split("/")[2]


class Parse(unittest.TestCase):
    def test_the_hosts_own(self):
        for url, port in (("http://localhost:3000/x", 3000), ("http://LOCALHOST", 80), ("https://localhost/", 443),
                          ("http://127.0.0.1:8000", 8000), ("http://127.1:8000", 8000), ("http://0x7f.1:80", 80),
                          ("http://2130706433:5173/", 5173), ("http://0177.0.0.1/", 80), ("http://0.0.0.0:3000", 3000),
                          ("http://0/", 80), ("http://[::1]:3000/", 3000), ("http://[::]:3000/", 3000),
                          ("http://[::ffff:127.0.0.1]:3000/", 3000), ("http://shop.localhost:3000/", 3000),
                          ("http://localhost.localdomain/", 80)):
            with self.subTest(url):
                a = remote_address.parse(url, "devbox")
                self.assertEqual((a.own, a.port), (True, port))

    def test_addresses_elsewhere(self):
        for url in ("https://example.com/a?b=c#d", "http://192.168.1.20:3000/", "http://devbox:3000/",
                    "http://localhost.example.com/", "http://[fd00::1]/", "http://my_box.lan/"):
            with self.subTest(url):
                self.assertFalse(remote_address.parse(url, "devbox").own)

    def test_refused(self):
        for url, says in (("mailto:a@b.example", "mail_draft"), ("file:///srv/index.html", "Serve its folder"),
                          ("/srv/index.html", "Serve its folder"), ("~/x.html", "Serve its folder"),
                          ("index.html", "serve its folder"), ("javascript:alert(1)", "http://"),
                          ("http:localhost:3000", "http://"), ("http:/localhost:3000", "http://"),
                          ("http:///localhost:3000", "plain host"), ("http://a@localhost:3000/", "plain host"),
                          ("http://%6cocalhost/", "plain host"), ("http://ｌocalhost/", "plain host"),
                          ("http://localhost./", "plain host"), ("http://example.com\\@localhost/", "plain host"),
                          ("http://exa\tmple.com/", "plain host"), ("http://localhost:99999/", "no port"),
                          ("http://127.0.0.53/", "Only localhost"), ("http://[:::]/", "isn't an IPv6"), ("", "http://")):
            with self.subTest(url), self.assertRaises(ValueError) as e:
                remote_address.parse(url, "devbox")
            self.assertIn(says, str(e.exception))


class Allow(unittest.TestCase):
    def test_one_hosts_port(self):
        self.assertEqual(remote_address.site("http://127.0.0.1:3000/a", "devbox", plain),
                         "first localhost:3000 on devbox")
        self.assertEqual(remote_address.site("http://[::1]:3000/", "jari@box", plain), "first localhost:3000 on jari@box")
        self.assertEqual(remote_address.site("http://localhost/", "devbox", plain), "first localhost:80 on devbox")
        self.assertEqual(remote_address.site("https://example.com/a", "devbox", plain), "first example.com")
        # What asks every time here (a redirect, a long query) does so there too
        self.assertEqual(remote_address.site("http://localhost:3000/?u=//x", "devbox", lambda url: "yes"), "yes")

    def test_the_card_names_the_host(self):
        self.assertEqual(remote_address.card("https://example.com/", "devbox"), {"Asked by": "A session on devbox"})
        self.assertIn("Port 3000 of devbox", remote_address.card("http://localhost:3000/", "devbox")["Opens"])


class Here(unittest.TestCase):
    def look_up(self, *ips, error=None):
        return mock.patch.object(socket, "getaddrinfo", side_effect=error,
                                 return_value=[(2, 1, 6, "", (ip, 80)) for ip in ips])

    def test_a_site_as_it_is(self):
        with self.look_up("93.184.215.14"):
            self.assertEqual(remote_address.here("https://example.com/a?b#c", "devbox"),
                             ("https://example.com/a?b#c", ""))
        with self.look_up(error=socket.gaierror(socket.EAI_AGAIN, "later")):
            self.assertEqual(remote_address.here("https://example.com/", "devbox")[0], "https://example.com/")

    def test_a_name_that_is_this_computer(self):
        for ip in ("127.0.0.1", "127.0.1.1", "::1", "::ffff:127.0.0.1", "0.0.0.0"):
            with self.subTest(ip), self.look_up(ip), self.assertRaises(ValueError) as e:
                remote_address.here("http://localtest.me:3000/", "devbox")
            self.assertIn("that computer itself", str(e.exception))

    def test_a_name_only_the_host_knows(self):
        with self.look_up(error=socket.gaierror(socket.EAI_NONAME, "no")), self.assertRaises(ValueError) as e:
            remote_address.here("http://shop.test/", "devbox")
        self.assertIn("localhost address", str(e.exception))

    def test_the_hosts_own_by_its_name(self):
        import remote_forward
        for url, host, opens in (
                ("http://localhost:3000/a?b=1#c", "devbox", "http://devbox.localhost:4001/a?b=1#c"),
                ("https://127.0.0.1:3000", "jari@Web.example", "https://web-example.localhost:4001"),
                ("http://shop.localhost:3000/", "devbox", "http://shop.localhost:4001/")):
            with self.subTest(url), mock.patch.object(remote_forward, "open_port", return_value=4001) as port:
                self.assertEqual(remote_address.here(url, host)[0], opens)
                port.assert_called_once_with(host, 3000)


if __name__ == "__main__":
    unittest.main()

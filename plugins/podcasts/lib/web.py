"""Podcasts' requests from this computer, by Reader's HTTP (plugins/reader/lib/net.py: a deadline, a size limit, only the
public web unless the user gave a local address themselves)."""
import importlib.util
from pathlib import Path

import store

_spec = importlib.util.spec_from_file_location("reader_net", Path(__file__).resolve().parents[2] / "reader/lib/net.py")
net = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(net)
net.UA = "Mozilla/5.0 (X11; Linux) NightdrivePodcasts/0.1 (+https://nightdrive.sh)"

LIMIT = 32 * 1024 * 1024        # bytes, as the Hub's service takes at most (hub/podcasts/net.py)
NotModified = net.NotModified


def fetch(url, etag="", modified="", local=False, saw=lambda local: None):
    """(bytes, ETag, Last-Modified). local: the address may be on the local network, and then must be; saw() is told which."""
    local = local and net.is_local(url)
    try:
        data, _, headers = net.get(url, limit=LIMIT, etag=etag, modified=modified, local=local, pin=local)
    except net.Error as e:
        raise (store.Offline if isinstance(e, net.Unreachable) else store.Error)("%s: %s" % (url.partition("?")[0], e)) from None
    if len(data) >= LIMIT:
        raise store.Error("%s: too big" % url.partition("?")[0])
    saw(local)
    return data, headers.get("etag", ""), headers.get("last-modified", "")


def get(url, local=False):
    return fetch(url, local=local)[0]


def stream(url, headers=None, local=False):
    """An open reply to read piece by piece (net.stream). local: the address may be on the local network."""
    try:
        return net.stream(url, headers, local)
    except net.Error as e:
        raise (store.Offline if isinstance(e, net.Unreachable) else store.Error)(str(e)) from None

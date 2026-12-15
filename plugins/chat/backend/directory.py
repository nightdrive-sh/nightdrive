"""The search's directory (#5148): every network's channels, straight from one of its servers, kept in directory.json
and fetched at most once a day; a server just added, or a network networks.json has gained since (#5221), at once.
A part of Chatd (its home, known, lock, emit, own_servers), apart for the file's size."""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import ircclient
import network

DIRECTORY_AGE = 24 * 3600     # the channel list is fetched at most once a day (#5148: ~45 s, 3 MB, nine networks)
DIRECTORY_MIN = 3             # a channel with fewer people isn't worth searching: most are someone's own
TOPIC_MAX = 160
DIRECTORY_RETRY = 3600        # a network that didn't answer is asked again after an hour


class Directory:
    _fetching = False
    _tried = {}         # when each network was last asked, by this chatd (set anew in __init__)

    def _write_directory(self, path, data):
        # Under the lock, and a temporary file of its own: a removal and a fetch may write at once (#5200's review)
        with self.lock:
            tmp = f"{path}.{threading.get_ident()}.tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, path)

    def directory(self):
        new = self.own_servers()
        if new is not None:         # another computer added or removed one of one's own (#5200)
            self.emit("networks", networks=self.shown_networks())
        path = os.path.join(self.home, "directory.json")
        cached = self._load(path, {"fetched": 0, "channels": [], "notes": []})
        if cached["channels"]:
            self.emit("directory", **cached)
        if time.time() - cached["fetched"] < DIRECTORY_AGE or self._fetching:
            # A server just added, and a network networks.json has gained since the list was kept (QuakeNet, #5221,
            # waited a day for the list's age): its channels at once, put with the others'. Such a network is one with
            # no channels in the list; one that didn't answer is asked again after an hour, as the full fetch does.
            # Not one's own servers: one is listed as it is added (new), and a mistyped one isn't asked again and again
            now, listed = time.time(), {c["network"] for c in cached["channels"]}
            missing = [k for k, v in list(self.known.items()) if not v.get("own") and k not in listed
                       and now - self._tried.get(k, 0) > DIRECTORY_RETRY]
            if new or missing:
                self.list_one(*{*(new or []), *missing})
            return
        self._fetching = True
        if not cached["channels"]:
            self.emit("directory", fetched=0, channels=[], notes=[], fetching=True)
        threading.Thread(target=self._fetch, args=(path, cached), daemon=True).start()

    def list_one(self, *keys):
        """A server just added (#5197), here or on another computer: its channels at once, put with the others', not
        after the day's wait. A full fetch running asks it already (it is in known)."""
        if self._fetching:
            return
        self._fetching = True
        path = os.path.join(self.home, "directory.json")
        cached = self._load(path, {"fetched": 0, "channels": [], "notes": []})
        threading.Thread(target=self._fetch, args=(path, cached, set(keys)), daemon=True).start()

    def _fetch(self, path, cached, only=None):
        def one(item):
            key, n = item
            try:
                chans, _ = ircclient.list_direct(n["host"], int(n["port"]), tls=n.get("tls", True))
                return key, chans, ""
            except Exception as e:      # noqa: BLE001: one network's trouble (a timeout, a line not as expected)
                return key, None, f"{n['name']}: {e or type(e).__name__}"
        out, notes, failed = [], [], set()
        try:
            with self.lock:     # own_servers changes known on the serve thread meanwhile
                known = dict(self.known)
            asked = {k: v for k, v in known.items() if not only or k in only}
            self._tried.update(dict.fromkeys(asked, time.time()))
            with ThreadPoolExecutor(len(asked) or 1) as pool:
                for key, chans, note in pool.map(one, asked.items()):
                    if chans is None:
                        notes.append(note)
                        failed.add(key)
                        continue
                    out += [{"network": key, "name": c["name"], "people": c["users"],
                             "topic": network.plain(c["topic"])[:TOPIC_MAX]}
                            for c in chans if c["users"] >= DIRECTORY_MIN and c["name"] != "*"]
            # A network that didn't answer keeps what it had, and is asked again in an hour, not a day. Not for a server
            # of one's own: a mistyped one would have every network listed again each hour (#5197's review)
            out += [c for c in cached["channels"] if c["network"] in failed or only and c["network"] not in only]
            with self.lock:
                out = [c for c in out if c["network"] in self.known]       # not a server removed meanwhile (#5200)
            out.sort(key=lambda c: -c["people"])
            retry = {k for k in failed if not asked[k].get("own")}
            fetched = cached["fetched"] if only else time.time() - (DIRECTORY_AGE - DIRECTORY_RETRY if retry else 0)
            got = {"fetched": fetched, "channels": out, "notes": cached.get("notes", []) if only else notes}
            if only and failed:
                self.emit("failed", why=f"Couldn't list the channels of {notes[0]}")
            if out:         # nothing at all (offline): the next search tries again
                self._write_directory(path, got)
            self.emit("directory", **got)
        finally:
            self._fetching = False

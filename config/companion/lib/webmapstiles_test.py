"""The map's tiles on the page (#6133): one that two ask for is fetched once, also when the second looked for it among the
kept ones just before the first's answer was kept; one that nobody waits for any more is stopped, and fetched when asked for again.

    .github/ci/check.py --test config/companion/lib/webmapstiles_test.py
"""
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from webmaps_drive import TILES, MapsPage, Service  # noqa: E402

DRIVE = r"""
await open();
// The list of the tiles is kept first, so that each below asks for its tile alone
out.list = await ev(`(async () => { window.T = await import("/mapsmap.js"); window.words = d => new TextDecoder().decode(d);
  return words(await T.tile(9, 0, 0, new AbortController())); })()`);

// The second's look for the tile finds none, but it hears so only once the first's answer is being kept; and that takes until it has heard
await ev(`(() => {
  const store = IDBObjectStore.prototype, { get, put } = store, KEY = "9/1/1";
  let putting, heard; const isPut = new Promise(r => putting = r), hasHeard = new Promise(r => heard = r);
  window.looks = []; window.puts = 0;
  const after = (real, wait, then) => { const r = {}; real.onsuccess = async () => { r.result = real.result; await wait(); r.onsuccess(); then?.(); }; return r; };
  store.get = function (key) {
    const real = get.call(this, key);
    if (key !== KEY) return real;
    const nth = looks.push(null) - 1;
    return after(real, async () => { looks[nth] = real.result ? "kept" : "none"; if (nth) await isPut; }, () => { if (nth) setTimeout(heard, 50); });
  };
  store.put = function (row) {
    const real = put.call(this, row);
    if (row.key !== KEY) return real;
    puts++; putting();
    return after(real, () => hasHeard);
  };
  window.both = Promise.all([0, 1].map(() => T.tile(9, 1, 1, new AbortController()))).then(a => a.map(words));
})()`);
out.looked = await until(`looks.length === 2 && looks.every(Boolean)`);
out.looks = await ev(`looks.join()`);
await told("looked");
out.both = await ev(`both.then(b => b.join())`);
out.puts = await ev(`puts`);

// One of two stops: the other gets it. Both stop: the request does too, and the next one asks anew
await ev(`(() => { window.ends = [0, 1, 2, 3].map(() => new AbortController());
  window.got = ends.map((end, i) => T.tile(9, 2, i < 2 ? 0 : 1, end).then(words, () => "stopped")); })()`);
await told("two");
await ev(`[0, 2, 3].forEach(i => ends[i].abort())`);
out.stopped = await ev(`Promise.all(got.slice(2)).then(a => a.join())`);
await told("stopped");
out.other = await ev(`got[1]`);
out.anew = await ev(`T.tile(9, 2, 1, new AbortController()).then(words)`);
"""


class TilesTest(MapsPage):
    steps = DRIVE

    def setUp(self):
        super().setUp()
        self.go = {"9/1/1": threading.Event(), "9/2/0": threading.Event(), "9/2/1": threading.Event()}
        self.came = {t: threading.Event() for t in self.go}
        for e in self.go.values():
            self.addCleanup(e.set)

        def answer(host, path):
            if host != TILES or not path.endswith(".pbf"):
                return None
            tile = path[:-4].split("_pt/")[1]
            if tile in self.go:
                self.came[tile].set()
                self.go[tile].wait(60)
            return 200, tile.encode()
        Service.more = answer

    def at(self, step):
        if step == "looked":
            self.go["9/1/1"].set()
        elif step == "two":
            for tile in ("9/2/0", "9/2/1"):
                self.assertTrue(self.came[tile].wait(30), tile)
        elif step == "stopped":
            self.go["9/2/0"].set()
            self.go["9/2/1"].set()

    def asked(self, tile):
        return sum(p.endswith(f"/{tile}.pbf") for _, p, _ in Service.asked)

    def test_tiles(self):
        s, _ = self.drive(390, 844)
        self.assertEqual([], s["errors"])
        self.assertEqual("9/0/0", s["list"])
        self.assertTrue(s["looked"])
        self.assertEqual("none,none", s["looks"])
        self.assertEqual("9/1/1,9/1/1", s["both"])
        self.assertEqual(1, self.asked("9/1/1"), "fetched again while it was being kept")
        self.assertEqual(1, s["puts"], "kept once for each who asked")
        self.assertEqual("9/2/0", s["other"], "stopped, though another wanted it")
        self.assertEqual(1, self.asked("9/2/0"))
        self.assertEqual("stopped,stopped", s["stopped"])
        self.assertEqual("9/2/1", s["anew"])
        self.assertEqual(2, self.asked("9/2/1"))


if __name__ == "__main__":
    unittest.main()

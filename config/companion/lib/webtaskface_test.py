"""The home's Tasks tile smaller than its rows whole (#5996): the day comes before the project on the second line, late
in the Tasks view's colour, and the title has the row's whole width; a task without a day has its project alone. At
4×1, 4×2 and 4×3, on a phone and an iPad, and nothing past the tile's edge. Today's largest list says Tomorrow on its
second line too. The demo's server in a headless Chromium (webhomeedit_test.py's). SHOTS=DIR keeps its pictures.

    .github/ci/check.py --test config/companion/lib/webtaskface_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webhomeedit_test as edit  # noqa: E402

DRIVE = edit.DRIVE[:edit.DRIVE.index("// A finger that moves at once")] + r"""
await until(`import("/taskdata.js").then(d => d.data.loaded)`);
// The first two in Needs you: one late with a long title, one with no day
out.sizes = {};
for (const size of ["4x1", "4x2", "4x3"]) {
  await ev(`(async () => {
    const o = await import("/homeorder.js"), a = await import("/api.js"), d = await import("/taskdata.js"), s = await import("/taskstatus.js");
    const rows = s.needsRows(s.model());
    window.picked ??= rows.map(r => r.id);
    const [late, bare] = window.picked.map(id => d.data.tasks.find(t => t.uid === id));
    late.title = "Companion: the front page's title takes the whole width of its row"; late.due = d.addDays(d.isoDay(new Date()), -1);
    bare.due = "${size}" === "4x1" ? late.due : "";      // one without a day comes first, and 4×1 has only the first
    o.setOrder(["tasks", "today", "deck"], { tasks: "${size}", today: "${size}" });
    a.store.listeners.forEach(f => f(a.store.state));
  })()`);
  await sleep(400);
  out.sizes[size] = await ev(`(() => {
    const t = document.querySelector('[data-tile="tasks"]'), r = t.getBoundingClientRect(), danger = document.createElement("i");
    danger.style.color = "var(--danger)"; t.append(danger); const red = getComputedStyle(danger).color; danger.remove();
    const rows = [...t.querySelectorAll(".tf-line, .tf-row")].filter(e => e.offsetHeight).map(e => {
      const b = e.querySelector("b").getBoundingClientRect(), sub = e.querySelector(".tf-words > span"), late = sub.querySelector(".tf-late");
      return { title: e.querySelector("b").textContent, sub: sub.textContent, late: late && getComputedStyle(late).color === red ? late.textContent : "",
               full: r.right - b.right < 20, inside: e.getBoundingClientRect().bottom <= r.bottom };
    });
    return { rows, ends: t.querySelectorAll(".tf-row > em").length,
             today: [...document.querySelectorAll('[data-tile="today"] .tf-row')].map(e => [e.querySelector(".tf-words > span")?.textContent || "", e.querySelector(":scope > em")?.textContent || ""]) }; })()`);
  await shot(size);
}
console.log(JSON.stringify(out));
process.exit(0);
"""


@unittest.skipUnless(edit.CHROMIUM and edit.NODE, "needs Chromium and Node for a headless page")
class TaskFaceTest(unittest.TestCase):
    def check(self, width, height, shown):
        s, _ = edit.HomeEditTest.drive(width, height, "reduce", DRIVE)
        for size, n in zip(("4x1", "4x2", "4x3"), shown):
            with self.subTest(size=size):
                got = s["sizes"][size]
                rows = got["rows"]
                self.assertEqual(len(rows), n, rows)
                self.assertTrue(all(r["full"] and r["inside"] for r in rows), rows)
                self.assertEqual(got["ends"], 0)
                late = [r for r in rows if r["late"]]
                self.assertEqual([(r["late"], r["sub"]) for r in late], [("Yesterday", "Yesterday · Nightdrive")], rows)
                if n > 1:
                    self.assertIn("Nightdrive", [r["sub"] for r in rows])      # no day: the project alone
                if size == "4x3":
                    self.assertFalse(any(end for _, end in got["today"]), got["today"])

    def test_phone(self):
        self.check(390, 844, (1, 2, 4))

    def test_ipad(self):
        self.check(1180, 820, (1, 3, 4))


if __name__ == "__main__":
    unittest.main()

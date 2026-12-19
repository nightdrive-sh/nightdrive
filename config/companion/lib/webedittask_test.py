"""A task's page's sheets in New task's look (web/tasksheet.js, #5483): Edit has Cancel, its name with the task's
number and Save on its head, the title large in a field of its own, the due a chip whose tap opens its choices (a
quick day folding them and naming the day on the chip) and the note under them. Saving says so on Save (a spinner,
"Saving…") with the sheet taking nothing more and a tap beside it leaving it open, then the task has the title as one
line and the due picked. The page's Title sheet saves with Enter, its Due sheet shows the choices at once. The demo's
server in a headless Chromium driven through its DevTools protocol (webnewtask_test.py's), its edit slowed in the page.

    .github/ci/check.py --test config/companion/lib/webedittask_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webnewtask_test as base  # noqa: E402  (a module, so its own tests aren't run again from here)

TITLE = "The Hub's merge cases, all of them"

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, the title to save
DRIVE = base.DRIVE[:base.DRIVE.index("const out = {};")] + r"""
const sheetLook = `JSON.stringify({
  head: [...document.querySelectorAll('.tk-edit .tk-new-head > *')].map(x => x.textContent.trim()),
  title: document.querySelector('.tk-edit .tk-new-title')?.value ?? null,
  chip: document.querySelector('.tk-edit .tk-c-due span')?.textContent.trim() ?? null,
  panel: !!document.querySelector('.tk-edit .tk-p-due') && !document.querySelector('.tk-edit .tk-p-due').hidden,
  note: !!document.querySelector('.tk-edit .tk-f-note') })`;
const out = {};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 1, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="tasks"]')`);
await click('[data-app="tasks"]');
await until(`!!document.querySelector('.tk-row')`);
await click(".tk-row");
await until(`!!document.querySelector('.tp-editall')`);
out.number = await ev(`document.querySelector('.tp-meta')?.textContent.match(/#\\d+/)?.[0] ?? ''`);
out.was = await ev(`document.querySelector('.tp-title').textContent.trim()`);
await click(".tp-editall");
await until(`!!document.querySelector('.tk-edit')`);
out.opened = JSON.parse(await ev(sheetLook));
await click(".tk-edit .tk-c-due");
out.dueOpen = JSON.parse(await ev(sheetLook));
await click('.tk-edit .tk-p-due [data-day]:nth-child(3)');     // Tomorrow
out.dayPicked = JSON.parse(await ev(sheetLook));
await ev(`(() => { const t = document.querySelector('.tk-edit .tk-new-title');
  t.value = ${JSON.stringify("  " + TITLE.replace(", ", ",\n") + "  ")}; t.dispatchEvent(new Event('input')); })()`);
await ev(`(() => { const f = window.fetch; window.fetch = async (u, o) => {
  if (String(u).includes('/api/tasks/edit')) await new Promise(r => setTimeout(r, 1500)); return f(u, o); }; })()`);
await click(".tk-edit .yes");
out.busy = JSON.parse(await ev(`JSON.stringify({ yes: document.querySelector('.tk-edit .yes').textContent.trim(),
  spin: !!document.querySelector('.tk-edit .yes .spin'), inert: document.querySelector('.tk-edit').inert })`));
await ev(`(() => { const s = document.querySelector('.scrim'); const o = { bubbles: true, clientX: 2, clientY: 2 };
  s.dispatchEvent(new PointerEvent('pointerdown', o)); s.dispatchEvent(new MouseEvent('click', o)); })()`);
out.heldOpen = await ev(`!!document.querySelector('.tk-edit')`);
await until(`!document.querySelector('.tk-edit')`);
const saved = async () => (await ev(`fetch('/api/tasks').then(r => r.json()).then(j => j.tasks)`))
  .filter(t => "#" + t.number === out.number).map(t => ({ title: t.title, due: t.due }))[0];
out.saved = await saved();
out.today = await ev(`fetch('/api/tasks').then(r => r.json()).then(j => j.today)`);
// The Title sheet from a tap on the title: Enter saves
await until(`document.querySelector('.tp-title')?.textContent.trim() === ${JSON.stringify(TITLE)}`);
await click(".tp-title");
await until(`!!document.querySelector('.tk-edit')`);
out.titleSheet = JSON.parse(await ev(sheetLook));
out.titleFocused = await ev(`document.activeElement === document.querySelector('.tk-edit .tk-new-title')`);
await ev(`(() => { const t = document.querySelector('.tk-edit .tk-new-title'); t.value = 'Merge cases';
  t.dispatchEvent(new Event('input')); t.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); })()`);
await until(`!document.querySelector('.tk-edit')`);
out.renamed = (await saved()).title;
// A title of two spaces, from the desktop: Edit's save of the due alone doesn't send it back as one line
await ev(`(async () => { const t = (await (await fetch('/api/tasks')).json()).tasks.find(t => "#" + t.number === ${JSON.stringify(out.number)});
  await fetch('/api/tasks/edit', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Companion': '1' },
    body: JSON.stringify({ uid: t.uid, title: 'Merge  cases ' }) }); })()`);
out.twoSpaces = await until(`document.querySelector('.tp-title')?.textContent.trim() === 'Merge  cases'`);
await ev(`(() => { window.sent = []; const f = window.fetch; window.fetch = async (u, o) => {
  if (String(u).includes('/api/tasks/edit')) window.sent.push(JSON.parse(o.body)); return f(u, o); }; })()`);
await click(".tp-editall");
await until(`!!document.querySelector('.tk-edit')`);
await click(".tk-edit .tk-c-due");
await click('.tk-edit .tk-p-due [data-day]:nth-child(2)');     // Today
await click(".tk-edit .yes");
await until(`!document.querySelector('.tk-edit')`);
out.dueOnly = await ev(`window.sent.map(b => Object.keys(b).sort())`);
// The Due sheet from a tap on the due: its choices at once
await click(".tp-due");
await until(`!!document.querySelector('.tk-edit')`);
out.dueSheet = JSON.parse(await ev(sheetLook));
console.log(JSON.stringify(out));
process.exit(0);
"""


class EditSheetTest(base.NewTaskSheetTest):
    def check(self, width, height):
        s = self.drive(width, height, DRIVE, TITLE)
        num = s["number"]
        self.assertTrue(num, s)
        o = s["opened"]
        self.assertEqual(o["head"], ["Cancel", "Edit" + num, "Save"])
        self.assertEqual(o["title"], s["was"])
        self.assertEqual(o["chip"], "No due")              # the demo's first task has none
        self.assertFalse(o["panel"])                       # folded until the chip is tapped
        self.assertTrue(o["note"])
        self.assertTrue(s["dueOpen"]["panel"])
        self.assertFalse(s["dayPicked"]["panel"])          # a quick day folds it
        self.assertEqual(s["dayPicked"]["chip"], "Tomorrow")
        self.assertEqual(s["busy"], {"yes": "Saving…", "spin": True, "inert": True})
        self.assertTrue(s["heldOpen"])                     # a tap beside it while saving leaves it open
        self.assertEqual(s["saved"]["title"], TITLE)        # one line, trimmed
        self.assertGreater((s["saved"]["due"] or "")[:10], s["today"])
        self.assertEqual(s["titleSheet"]["head"], ["Cancel", "Title" + num, "Save"])
        self.assertTrue(s["titleFocused"])
        self.assertEqual(s["renamed"], "Merge cases")
        self.assertEqual(s["dueSheet"]["head"], ["Cancel", "Due" + num, "Save"])
        self.assertTrue(s["dueSheet"]["panel"])            # nothing else to pick: open at once
        self.assertIsNone(s["dueSheet"]["chip"])
        self.assertTrue(s["twoSpaces"])
        self.assertEqual(s["dueOnly"], [["due", "uid"]])     # the title as it was, not sent


if __name__ == "__main__":
    unittest.main()

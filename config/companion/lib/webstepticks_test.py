"""Yours to do on a task's page (web/tasknote.js, web/stepticks.js, #6032): a tap on a step's box or its words ticks it, another
opens it again; the computer has it, and what it says of a step shows here. Its command's block is copied, never a tick
or a run. A refused tick is taken back. As in the iOS app, whose copy gets the tick through the Hub later, the page
keeps it over a copy without it, and lets the copy speak again once it has it. With the computer off the boxes are
dimmed. The demo's server in a headless Chromium (webnewtask_test.py's); SHOTS=DIR keeps pictures.

    .github/ci/check.py --test config/companion/lib/webstepticks_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import webnewtask_test as base  # noqa: E402  (a module, so its own tests aren't run again from here)

# Prints one JSON object of what it saw. argv: the page's port, DevTools' port, width, height, where pictures go or "-"
DRIVE = base.DRIVE[:base.DRIVE.index("const out = {};")] + r"""
import { writeFileSync } from "node:fs";
const out = {};
// The page looks again when it comes to the front: asked for here, or the test would mostly wait for its every few seconds
const looked = async (e, ms = 15000) => { for (let t = 0; t < ms; t += 300) {
  await ev(`document.dispatchEvent(new Event('visibilitychange'))`); await sleep(300); if (await ev(e)) return true; } return false; };
const shot = async name => {
  if (TITLE === "-") return;
  const r = await cmd("Page.captureScreenshot", { format: "png" });
  writeFileSync(`${TITLE}/${name}-${W}.png`, Buffer.from(r.result.data, "base64"));
};
await cmd("Emulation.setDeviceMetricsOverride", { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
await cmd("Page.navigate", { url: `http://127.0.0.1:${PORT}/` });
await until(`!!document.querySelector('[data-app="tasks"]')`);
// What the page asks of the server, and the server's own word on the step
await ev(`(() => { window.sent = []; window.real = window.fetch; window.fetch = async (u, o) => {
  if (o?.method === 'POST') window.sent.push(String(u)); return (window.stand || window.real)(u, o); }; })()`);
const server = () => ev(`real('/api/tasks').then(r => r.json()).then(j => !!j.tasks.find(t => t.number === 4111).steps[0].done)`);
const page = `document.querySelector('.tp-step')?.classList.contains('on')`;
const both = async () => [await ev(page), await server()];
await ev(`dispatchEvent(new CustomEvent('nightdrive:open-task', { detail: { number: 4111 }, cancelable: true }))`);
await until(`!!document.querySelector('.tk-page .tp-step:not(.off)')`);
await sleep(500);
out.opened = await both();
await shot("step-open");
await click(".tp-tick"); await sleep(400);
out.ticked = await both();
out.role = await ev(`document.querySelector('.tp-tick').getAttribute('aria-checked')`);
await shot("step-ticked");
await click(".tp-words"); await sleep(400);
out.unticked = await both();
// The command: its text and its copy button tick nothing
await click(".tp-step .pre code"); await click(".tp-step .pre .copy"); await sleep(300);
out.command = await both();
out.sent = await ev(`[...new Set(window.sent.filter(u => u.includes('/tasks/')))]`);
// Changed elsewhere (the desktop): the page's next look shows it
const uid = await ev(`real('/api/tasks').then(r => r.json()).then(j => j.tasks.find(t => t.number === 4111).uid)`);
const elsewhere = on => ev(`real('/api/tasks/step', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Companion': '1' },
  body: JSON.stringify({ uid: ${JSON.stringify(uid)}, step: { text: 'Rebuild the website', cmd: 'tools/build.sh', at: 0 }, on: ${on} }) }).then(r => r.status)`);
await elsewhere(true);
out.fromDesk = await looked(page);
await elsewhere(false);
out.fromDeskBack = await looked(`!(${page})`);
// The iOS app: its copy (source app) hasn't the tick yet, whatever version it is asked with
await ev(`(async () => { window.copy = await (await real('/api/tasks')).json(); window.looks = 0;
  window.stand = async (u, o) => {
    if (!/\\/api\\/tasks(\\?|$)/.test(String(u))) return real(u, o);
    window.looks++;
    return new Response(JSON.stringify({ ...window.copy, source: 'app', version: 'c' + window.looks }), { headers: { 'Content-Type': 'application/json' } }); }; })()`);
await click(".tp-tick");
await looked(`window.looks > 2`); await sleep(300);
out.copyLate = await both();
// The Hub brings it, then an untick from the desktop: the copy is right again
await ev(`(() => { window.copy = structuredClone(window.copy); window.copy.tasks.find(t => t.number === 4111).steps[0].done = '20261226T220000Z'; window.looks = 0; })()`);
await looked(`window.looks > 1`);
await ev(`(() => { window.copy = structuredClone(window.copy); window.copy.tasks.find(t => t.number === 4111).steps[0].done = ''; window.looks = 0; })()`);
out.copyBack = await looked(`!(${page})`);
// Refused: shown at once, then taken back with why
await ev(`(() => { const was = window.stand; window.stand = (u, o) => String(u).endsWith('/api/tasks/step')
  ? new Promise(r => setTimeout(() => r(new Response(JSON.stringify({ error: "desk isn't on" }), { status: 503 })), 500)) : was(u, o); })()`);
await click(".tp-tick");
out.atOnce = await ev(page);
await until(`!!document.querySelector('.toast.bad')`);
out.refused = [await ev(page), await ev(`document.querySelector('.toast.bad')?.textContent.trim()`)];
// The computer off: its conversation isn't answered, and the box is dimmed
await ev(`(() => { const was = window.stand; window.stand = (u, o) => /\\/thread$/.test(String(u))
  ? Promise.resolve(new Response(JSON.stringify({ error: "desk isn't on" }), { status: 503 })) : was(u, o); })()`);
out.off = await until(`!!document.querySelector('.tp-step.off .tp-tick[disabled]')`, 25000);
await ev(`window.sent = []`);
await click(".tp-words");
out.offSent = await ev(`window.sent.filter(u => u.endsWith('/step')).length`);
await shot("step-off");
console.log(JSON.stringify(out));
process.exit(0);
"""


class StepTicksTest(base.NewTaskSheetTest):
    def check(self, width, height):
        s = self.drive(width, height, DRIVE, os.environ.get("SHOTS") or "-")
        self.assertEqual(s["opened"], [False, False], s)
        self.assertEqual((s["ticked"], s["role"]), ([True, True], "true"))
        self.assertEqual(s["unticked"], [False, False])          # a tap on its words
        self.assertEqual(s["command"], [False, False])
        self.assertEqual(s["sent"], ["/api/tasks/step"])         # nothing that runs it
        self.assertTrue(s["fromDesk"] and s["fromDeskBack"], s)
        self.assertEqual(s["copyLate"], [True, True])
        self.assertTrue(s["copyBack"])
        self.assertTrue(s["atOnce"])
        self.assertEqual(s["refused"], [False, "desk isn't on"])
        self.assertTrue(s["off"])
        self.assertEqual(s["offSent"], 0)


if __name__ == "__main__":
    unittest.main()

"""A message's pictures on the page (web/msgpics.js, #4793): the message names each on a line of its own and the threads
show them small, in a place kept for them, or as chips when there is no picture to show (web/sentpics.js, #6091); a task's conversation sends its words to the task they were written for or not at all when
another task opens during the upload; a session's field waits during the upload (words typed then would be lost) and
keeps its pictures when they can't go (Ask Claude on the Hub). A project manager's page (#4982) sends to its PM. All of them through the one row (writerow.js, #4990). The page's modules run in node with api.js, the
picture's preparing and the DOM made up; POST /api/pictures waits until the test lets it answer.

    .github/ci/check.py --test config/companion/lib/webpictures_test.py
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

STUBS = {
    "api.js": """
export const toasts = [];
export const toast = text => toasts.push(text);
export const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
""",
    "icons.js": "export const icon = name => `<i>${name}</i>`;",
    "taskpics.js": "export const prepare = async f => ({ name: f.name, data: 'AAAA', url: 'blob:' + f.name });",
    "lightbox.js": "export const openPictures = () => {};",
    "compose.js": "export const send = async () => true;",
    "glyph.js": "export const glyph = () => '';",
    "off.js": "export const inApp = false;",
    "region.js": "export const clock = () => '';",
    "steps.js": "export const logHTML = () => '';",
    "threadline.js": "export const taskLine = () => '', taskWords = String;",
    "toend.js": "export const toEnd = () => ({ check() {}, follow() {}, pin() {}, moved() {}, write() {}, following: () => true, reading: () => false });",
    "working.js": "export const workingHTML = () => '';",
    "returnto.js": "export const returning = () => {}, returningToo = () => {};",
    "askcard.js": "export const asksHere = () => false; export const askCard = () => () => {};",
    "speech.js": "export const Recognition = undefined; export const lang = () => 'en';",
    "keepselection.js": "export const holds = () => false, selecting = () => false, letGo = () => {};",
    "package.json": '{"type": "module"}',
}

PROG = r"""
class El {
  constructor() { this.on = {}; this.parts = {}; this.value = ""; this.hidden = false; this.readOnly = false;
                  this.style = {}; this.scrollTop = this.scrollHeight = this.clientHeight = this.offsetHeight = 0;
                  this.classList = { toggle() {} }; this.dataset = {}; }
  addEventListener(k, fn) { (this.on[k] ||= []).push(fn); }
  fire(k, e = {}) { for (const fn of this.on[k] || []) fn({ preventDefault() {}, stopPropagation() {}, target: this, ...e }); }
  querySelector(q) { return this.parts[q] ||= new El(); }
  querySelectorAll() { return []; }
  prepend() {} append() {} before() {} setAttribute() {} focus() {} blur() {} click() {}
}
globalThis.document = { createElement: () => new El(), activeElement: null, addEventListener() {} };
globalThis.getComputedStyle = () => ({ lineHeight: "22", paddingTop: "0", paddingBottom: "0" });
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.URL.revokeObjectURL = () => {};
const calls = [], waiting = [];
globalThis.fetch = (path, opt = {}) => {
  calls.push([path, opt.body ? JSON.parse(opt.body) : null]);
  const ok = body => ({ ok: true, status: 200, json: async () => body });
  if (path === "/api/pictures") return new Promise(r => waiting.push(() => r(ok({ name: "p.jpg", path: "/kept/p.jpg" }))));
  return Promise.resolve(ok(path.endsWith("/thread") ? { thread: [] } : {}));
};
const soon = () => new Promise(r => setTimeout(r, 5));
const dir = process.argv[1], out = {};
const A = await import(dir + "/api.js");
const M = await import(dir + "/msgpics.js");

out.message = M.withPictures("Look", [{ path: "/k/a.jpg" }, { path: "/k/b c.png" }]);
out.alone = M.withPictures("", [{ path: "/k/a.jpg" }]);
out.html = M.messageHTML("Look\n\n[Image: /k/a.jpg]\n\n[File: /k/n.pdf]");
const sized = (n, w, h) => ({ path: `/k/${n}`, name: n, url: `/api/named/${n}?of=task:1`, w, h });
out.one = M.messageHTML("Look\n\n[Image: /k/a.jpg]", A.esc, [sized("a.jpg", 1320, 2868)]);
out.two = M.messageHTML("[Image: /k/a.jpg]\n\n[Image: /k/b.png]\n\n[Image: /k/gone.png]", A.esc, [sized("b.png", 1200, 900), sized("a.jpg", 1320, 2868)]);
const S = await import(dir + "/sentpics.js");
const box1 = { w: 220, h: 180, min: 44 };
out.fit = [[1200, 900], [100, 80], [300, 7000], [4000, 100], [16, 16], [undefined, undefined]].map(([w, h]) => S.fit(w, h, box1));
S.keepSent("/k/own.png", { url: "blob:own", w: 600, h: 400 });
out.own = M.messageHTML("[Image: /k/own.png]", A.esc, []);
S.keepSent("/k/own.png", { url: "blob:newer", w: 600, h: 400 });      // its path used again (Ask Claude's goes once sent)
out.again = M.messageHTML("[Image: /k/own.png]", A.esc, []);
out.inline = M.messageHTML("one line [Image: /k/a.jpg] typed");

// The file input messagePictures made: the last element created whose change is listened to
const made = [];
const create = document.createElement;
document.createElement = () => { const e = create(); made.push(e); return e; };
const choose = async (...names) => { const input = made.filter(e => e.on.change).pop(); input.files = names.map(n => ({ name: n, type: "image/jpeg" })); input.fire("change"); await soon(); };

// A task's conversation: #1's words with a picture, and #2 opened while it uploads
const { threadView } = await import(dir + "/taskthread.js");
const box = new El();
const view = threadView(box);
// the row's element (writerow.js): the last one made with a Send
const rowOf = () => made.filter(e => e.parts[".wr-go"]).pop();
const taskRow = rowOf();
view.show({ uid: "u1", number: 1 }, {});
await choose("shot.jpg");
const area = taskRow.parts["textarea"];
area.value = "for one";
taskRow.parts[".wr-go"].fire("click");
await soon();
out.taskWaits = area.readOnly;
view.show({ uid: "u2", number: 2 }, {});
calls.length = 0;
waiting.shift()();
await soon();
out.taskSays = calls.filter(c => c[0].endsWith("/say"));
out.taskToast = A.toasts.pop();
// the same task throughout: its words and the picture's line go to it
view.show({ uid: "u3", number: 3 }, {});
await choose("shot.jpg");
area.value = "for three";
taskRow.parts[".wr-go"].fire("click");
await soon();
waiting.shift()();
await soon();
out.taskSaid = calls.filter(c => c[0].endsWith("/say")).map(c => [c[0], c[1].text]);

// A project manager's page (taskpm.js, #4982): its thread, its words and its picture go to the project's PM
const { PM } = await import(dir + "/taskthread.js");
const pmBox = new El();
const pmView = threadView(pmBox, { ...PM, got: g => { out.pmGot = g.name; } });
const pmRow = rowOf();
calls.length = 0;
pmView.show({ uid: "pm:cold-start-74", list: "cold-start-74", name: "Cold start PM", session: "" }, {});
await soon();
await choose("shot.jpg");
pmRow.parts["textarea"].value = "where are we";
pmRow.parts[".wr-go"].fire("click");
await soon();
waiting.shift()();
await soon();
out.pmCalls = calls.map(c => [c[0], c[1]?.to || c[1]?.text || null]);
// While it asks, the line written is its answer (taskpm.js's answer), not a message for a later turn
const answered = [];
const askBox = new El();
const askView = threadView(askBox, { ...PM, answer: () => async text => { answered.push(text); return true; } });
const askRow = rowOf();
askView.show({ uid: "pm:nightdrive", list: "nightdrive", name: "Nightdrive PM", session: "s" }, {});
await soon();
calls.length = 0;
askRow.parts["textarea"].value = "the first";
askRow.parts[".wr-go"].fire("click");
await soon();
out.pmAnswered = [answered, calls.filter(c => c[0].endsWith("/say")).length, askRow.parts["textarea"].value];

// A session's field: it waits during the upload, and Ask Claude on the Hub keeps the pictures picked
const { writeBar } = await import(dir + "/writebar.js");
const sent = [];
let where = "ask";
const el = new El();
const bar = writeBar(el, "s", { atEnd: () => true, toEnd() {}, to: async (w, f) => { sent.push([w, f]); return true; },
                                pictures: () => where });
const wb = rowOf();
await choose("a.jpg");
wb.parts["textarea"].value = "what is it";
wb.parts[".wr-go"].fire("click");
await soon();
out.barWaits = wb.parts["textarea"].readOnly;
waiting.shift()();
await soon();
out.barSent = sent.splice(0);
out.barFree = wb.parts["textarea"].readOnly;
await choose("b.jpg");
where = null;
wb.parts["textarea"].value = "and this";
wb.parts[".wr-go"].fire("click");
await soon();
out.hubSent = sent.splice(0);
out.hubToast = A.toasts.pop();
out.hubKept = wb.parts["textarea"].value;
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs node to run the page's modules")
class MessagePictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            for name in ("msgpics.js", "sentpics.js", "taskthread.js", "keptlines.js", "keepplace.js", "writebar.js", "messagehint.js", "writerow.js", "fieldmic.js"):
                shutil.copy(os.path.join(WEB, name), d)
            for name, text in STUBS.items():
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            p = subprocess.run([NODE, "--input-type=module", "-e", PROG, d], capture_output=True, text=True, timeout=30)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.got = json.loads(p.stdout)

    def test_the_message_names_each_on_a_line_of_its_own(self):
        self.assertEqual(self.got["message"], "Look\n\n[Image: /k/a.jpg]\n\n[Image: /k/b c.png]")
        self.assertEqual(self.got["alone"], "[Image: /k/a.jpg]")

    def test_your_line_shows_them_as_chips(self):
        self.assertEqual(self.got["html"].split("<span")[0], "Look")
        self.assertIn("<i>image</i><span>a.jpg</span>", self.got["html"])
        self.assertIn("<i>paperclip</i><span>n.pdf</span>", self.got["html"])
        self.assertNotIn("[Image", self.got["inline"])
        self.assertTrue(self.got["inline"].startswith("one line  typed"))

    def test_a_picture_the_computer_has_is_small_in_a_place_of_its_size(self):
        self.assertIn('style="width:83px;height:180px"', self.got["one"])
        self.assertIn('data-big="/api/named/a.jpg?of=task:1&amp;big=1"', self.got["one"])
        self.assertNotIn("mp-file\"", self.got["one"])
        self.assertIn('class="mp-files"', self.got["one"])           # room between it and the words
        self.assertIn('class="mp-files alone"', self.got["two"])

    def test_several_are_side_by_side_in_their_order_and_one_gone_a_chip(self):
        two = self.got["two"]
        self.assertEqual(two.count("mp-pic"), 2)
        self.assertLess(two.index("a.jpg"), two.index("b.png"))
        self.assertIn("<i>image</i><span>gone.png</span>", two)
        self.assertIn('style="width:120px;height:90px"', two)

    def test_the_place_is_never_larger_than_the_picture_nor_a_line(self):
        self.assertEqual(self.got["fit"], [[220, 165], [100, 80], [44, 180], [220, 44], [44, 44], [220, 180]])

    def test_one_just_sent_shows_the_devices_own(self):
        self.assertIn('src="blob:own"', self.got["own"])
        self.assertIn('data-big="blob:own"', self.got["own"])
        self.assertIn('style="width:220px;height:147px"', self.got["own"])

    def test_a_path_used_again_shows_the_newer_picture(self):
        self.assertIn('src="blob:newer"', self.got["again"])
        self.assertNotIn("blob:own", self.got["again"])

    def test_another_task_opened_during_the_upload_gets_nothing(self):
        self.assertTrue(self.got["taskWaits"])
        self.assertEqual(self.got["taskSays"], [])
        self.assertIn("#1", self.got["taskToast"])

    def test_the_same_task_gets_its_words_and_the_pictures_line(self):
        self.assertEqual(self.got["taskSaid"], [["/api/tasks/3/say", "for three\n\n[Image: /kept/p.jpg]"]])

    def test_a_project_managers_page_talks_to_its_pm(self):
        self.assertEqual(self.got["pmCalls"], [["/api/pm/cold-start-74/thread", None], ["/api/pictures", "pm:cold-start-74"],
                                               ["/api/pm/cold-start-74/say", "where are we\n\n[Image: /kept/p.jpg]"]])

    def test_a_project_managers_question_is_answered_by_the_field(self):
        self.assertEqual(self.got["pmAnswered"], [["the first"], 0, ""])

    def test_a_sessions_field_waits_during_the_upload(self):
        self.assertTrue(self.got["barWaits"])
        self.assertFalse(self.got["barFree"])
        self.assertEqual(self.got["barSent"], [["what is it", [{"name": "p.jpg", "path": "/kept/p.jpg"}]]])

    def test_pictures_that_cant_go_are_kept_and_said(self):
        self.assertEqual(self.got["hubSent"], [])
        self.assertIn("Pictures", self.got["hubToast"])
        self.assertEqual(self.got["hubKept"], "and this")


if __name__ == "__main__":
    unittest.main()

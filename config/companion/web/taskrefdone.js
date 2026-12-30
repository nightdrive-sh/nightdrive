// A #N in a conversation whose task is done has a check in place of its # and is dimmer (#6369), as in the desktop's
// Tasks (its Thread.refDone): the user's Done alone, not Ready; not in a task's note, as there. By a style sheet of the
// numbers and never by the lines' HTML: a line written anew waits while it is read (toend.js), and a mark needn't. The #
// stays in the text, see-through, so it is what is copied and no line moves.
// Each number is a pill (taskpage.css), as there.
// The view's answer has the open tasks and those done in the last days; whether an older one is done is asked from the
// computer, once each. Until it says, and for a number no task has, there is no mark: nothing is guessed.
import { onSeen } from "./taskrefs.js";
import { data, load, onTasks } from "./taskdata.js";

const ASK_MS = 300;             // the numbers of a conversation's lines asked at once
const RETRY_MS = 60000;         // the computer didn't answer
const LOOK_MS = 5000;           // a session's view open with numbers in it: a change from elsewhere shows within seconds
const MOST = 200;               // numbers a request (taskview.py done_of)

const seen = new Set();         // the numbers in the lines shown so far
const known = new Map();        // number → done (true, false; null: no such task)
const listed = new Set();       // those the view's last answer had
let timer = 0, notBefore = 0, css = "";
const sheet = document.head.appendChild(document.createElement("style"));

function draw() {
  const done = [...seen].filter(n => known.get(n) === true).sort((a, b) => a - b);
  const at = `.tp-ref:is(${done.map(n => `[data-number="${n}"]`).join(",")}):not(.tp-note *)`;
  const now = done.length ? `${at} { color: var(--dim); background: color-mix(in srgb, var(--dim) 14%, transparent); } ${at} i::before { content: "\\e06c"; }` : "";
  if (now !== css) sheet.textContent = css = now;
}

function askSoon(ms = ASK_MS) { timer ||= setTimeout(ask, Math.max(ms, notBefore - Date.now())); }
async function ask() {
  timer = 0;
  const want = [...seen].filter(n => !known.has(n)).slice(0, MOST);
  if (!want.length || !data.loaded) return;       // the view's own answer first: most are in it
  try {
    const r = await fetch(`/api/tasks/done?n=${want.join(",")}`);
    if (!r.ok) throw new Error(String(r.status));
    const { done } = await r.json();
    for (const n of want) if (!known.has(n)) known.set(n, done[n] ?? null);
  } catch {
    notBefore = Date.now() + RETRY_MS;
  }
  draw();
  if ([...seen].some(n => !known.has(n))) askSoon();
}

function read() {
  const now = new Map(data.tasks.filter(t => t.number).map(t => [Number(t.number), !!t.done]));
  // One gone from the answer: done for days stays done; an open one was deleted, or done while nobody looked: asked anew
  for (const n of listed) if (!now.has(n) && known.get(n) === false) known.delete(n);
  listed.clear();
  for (const [n, done] of now) { known.set(n, done); listed.add(n); }
  draw();
  if ([...seen].some(n => !known.has(n))) askSoon();
}

// What is copied: the numbers as text. The browser would put their look in it too, the # see-through
document.addEventListener("copy", e => {
  const s = getSelection();
  if (e.defaultPrevented || !s.rangeCount || s.isCollapsed || e.target.closest?.("input, textarea")) return;
  const part = document.createElement("div");
  part.append(s.getRangeAt(0).cloneContents());
  const refs = part.querySelectorAll(".tp-ref");
  if (!refs.length) return;
  for (const a of refs) a.replaceWith(a.textContent);
  e.clipboardData.setData("text/plain", String(s));
  e.clipboardData.setData("text/html", part.innerHTML);
  e.preventDefault();
});

// A session's view over another than Tasks: tasks.js reads the tasks once a minute then
setInterval(() => {
  if (!document.hidden && document.querySelector("body > .detail .tp-ref")) load();
}, LOOK_MS);

onSeen(n => {
  if (seen.has(n)) return;
  seen.add(n);
  if (known.has(n)) draw(); else askSoon();
});
onTasks(read);
read();

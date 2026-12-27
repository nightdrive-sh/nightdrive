// A task's conversation on its page in the Tasks view (#4199), as the desktop page's Thread: its session's lines
// (GET /api/tasks/N/thread, `tasks thread`), the steps kept quiet as in a session's view (steps.js), and a field to
// message Claude under them (writerow.js) (POST /api/tasks/N/say, `tasks say`: the next turn, or the running one's next step, #4308; with no session
// yet it starts one), with pictures as the desktop's field takes them (msgpics.js: kept as the task's attachments, #4793). The conversation is the computer's alone: the app's copy through the Hub hasn't it. So the last
// one read of each task is kept on this device (KEEP), and with the computer off the page shows that, read only, with
// when it was read; a task never opened here while the computer was on says it is on the computer.
// A project manager's page (taskpm.js, #4982) is the same view on another source (PM below): `tasks pm show|say`.
import { esc, toast } from "./api.js";
import { letGo } from "./keepselection.js";
import { glyph } from "./glyph.js";
import { inApp } from "./off.js";
import { clock } from "./region.js";
import { logHTML } from "./steps.js";
import { keptLines } from "./keptlines.js";
import { withPictures } from "./msgpics.js";
import { writeRow } from "./writerow.js";
import { messageHint } from "./messagehint.js";
import { taskLine, taskWords } from "./threadline.js";
import { toEnd } from "./toend.js";
import { workingHTML } from "./working.js";
import { askCard, asksHere } from "./askcard.js";

const KEEP = "nightdrive.tasks.threads";   // localStorage: { number: { at, lines } }, the last KEPT tasks read
const KEPT = 12;
const KEEP_LINES = 300;      // the newest lines of each kept, their texts cut to KEEP_TEXT: localStorage is small
const KEEP_TEXT = 3000;
const LIVE_MS = 3000;        // how often an open page reads it again while its session works or asks
const IDLE_MS = 12000;       // and otherwise

// Where a thread comes from: a task's by its number (TASK), a project manager's by its list's id (PM). key: what it is
// kept and checked by ("" for none yet); base: its requests' path; to: msgpics.js's place for its pictures
const TASK = {
  key: t => t?.number || "",
  base: k => `/api/tasks/${k}`,
  to: k => `task:${k}`,
  empty: t => !t.number ? ["Not numbered yet", "A task added here gets its number, and can have a session, once the computer has it."]
    : t.session ? ["The session has said nothing yet.", ""]
    : t.waiting_by ? [`No session of its own: #${t.waiting_by}'s session did its work and asks there.`, ""]
    : ["No session yet.", "A message below starts the work, as Do task does on the computer."],
  hint: t => messageHint({ started: !!t.session, done: !!t.done }),
  label: k => `#${k}`,
};
export const PM = {
  key: t => t?.list ? "pm:" + t.list : "",
  base: k => `/api/pm/${encodeURIComponent(k.slice(3))}`,
  to: k => k,
  empty: t => t.session ? ["The project manager has said nothing yet.", ""]
    : ["No project manager yet.", "A message below starts it in the project's folder, as on the computer."],
  hint: t => messageHint({ pm: true, started: !!t.session }),
  label: () => "the project manager",
};

function kept() { try { return JSON.parse(localStorage.getItem(KEEP) || "{}"); } catch { return {}; } }
function keep(n, lines) {
  const all = kept();
  delete all[n];
  all[n] = { at: Date.now(), lines: lines.slice(-KEEP_LINES).map(({ pics, ...l }) =>      // the pictures are the computer's: their paths stay words
    l.text?.length > KEEP_TEXT ? { ...l, text: l.text.slice(0, KEEP_TEXT) } : l) };
  const ns = Object.keys(all).sort((a, b) => all[a].at - all[b].at);
  while (ns.length > KEPT) delete all[ns.shift()];
  try { localStorage.setItem(KEEP, JSON.stringify(all)); } catch { /* full: the page goes on without it */ }
}

// A thread's place() for the page's own Reload (taskreturn.js), as JSON: not its lines, which are asked for again, nor its
// pictures; one read at its end is at its end then too
export const keptThread = was => was && { uid: was.uid, open: was.open, top: was.end ? 1e9 : was.top, draft: { words: was.draft.words, pics: [] } };

// Words half written before the page's own Reload, a task's or a project manager's uid → its: the field's as its thread shows
export const halfWritten = new Map();

// The thread inside el (an element of the page's), for the task t ({number, session, done, …}) and its state st
export function threadView(el, src = TASK) {
  el.innerHTML = `<div class="tt-log"></div>
    <div class="tt-off" hidden></div>`;
  const log = el.querySelector(".tt-log"), off = el.querySelector(".tt-off");
  // the round ↓ while you read back (#4952), and the following: at the end, it stays there (#4992)
  const te = toEnd(log);
  // Under it what it asks, then the field (#5765)
  const ask = askCard(log.parentElement);
  let asker = null;               // its session in the state (sessions.py), whose question or permission the card is
  let t = null, st = {}, lines = null, readAt = 0, from = "", sig = "", lastLook = 0, looking = false;
  let opening = true;             // until the computer's own lines are drawn: the page opens at their end
  // Whether the thread's own request was last answered. Not GET /api/tasks/live's, which a computer may not answer
  // (a Companion without Tasks' lib beside it) while it answers this. In the app a computer that is off gets its 503
  // at once (AppScheme); in a browser the page came from the computer, so it is on until a request fails
  let reached = !inApp;
  const computerOn = () => reached;
  const open = new Set();          // the steps' folds opened
  const read = keptLines();        // what shows while one reads back
  const sent = [];                 // your words on their way, until the thread has them
  // The field (writerow.js, #4990): what is written goes to the thread it was written for, or not at all
  const row = writeRow({ send: (words, files, ctx) => send(words, files, ctx), pictures: () => src.to(src.key(t)),
                         begin: () => ({ n: src.key(t), uid: t?.uid }) });
  const write = row.el;
  el.append(write);

  function empty() {
    if (!src.key(t)) return src.empty(t);
    if (lines === null && !computerOn() && lastLook) return ["The conversation is on the computer", "It shows here when the computer is on."];
    if (lines === null) return ["", "Loading…"];
    return src.empty(t);
  }

  // still: the log stays where it is scrolled, whatever changes in it (a fold opened in place)
  function draw({ still = false, reading = te.reading() } = {}) {
    if (!t) return;
    const first = !sig || (opening && te.following());
    const live = st.kind === "working" || st.kind === "permission";
    const mine = sent.map(w => `<div class="msg you sending">${taskWords(w)}</div>`).join("");
    const { log: all, held } = read.of(lines || [], reading && !first);
    let html = all.length ? logHTML(all, { live, open, held, text: taskLine }) : "";
    if (!html) {
      const [a, b] = empty();
      html = `<div class="tt-empty">${a ? `<b>${esc(a)}</b>` : ""}${b ? `<span>${esc(b)}</span>` : ""}</div>`;
    }
    const on = computerOn() && !!src.key(t), asks = on && asksHere(asker);
    html += mine + (on && st.kind === "working" && !asks ? workingHTML() : "");
    off.hidden = on || !lines;
    off.innerHTML = from === "kept" ? `${glyph("cloud-off")}<span>The computer is off · as read ${esc(when(readAt))}</span>` : "";
    write.hidden = !on;
    ask(asks ? asker : null);
    el.classList.toggle("asks", asks);
    row.hint(src.hint(t));
    if (html === sig) return;
    sig = html;
    te.write(html, { still: still || first });
    if (first) te.follow();
  }

  async function look() {
    if (!src.key(t) || looking) return;
    const n = src.key(t);
    lastLook = Date.now();
    looking = true;
    try {
      const r = await fetch(`${src.base(n)}/thread`);
      reached = r.status !== 503;         // the app's answer for a computer that is off; any other is the computer's
      const got = await r.json();
      if (!r.ok) throw new Error(got.error || r.status);
      if (src.key(t) !== n) return;
      src.got?.(got);              // the PM's page takes its name and session from it (taskpm.js)
      lines = got.thread || [];
      readAt = Date.now();
      from = "computer";
      keep(n, lines);
      // your words are there now: no longer shown as on their way
      for (let i = sent.length - 1; i >= 0; i--) if (lines.some(l => l.role === "user" && l.text.trim() === sent[i])) sent.splice(i, 1);
    } catch (e) {
      if (e instanceof TypeError) reached = false;     // no connection at all
      if (src.key(t) !== n) return;
      const k = kept()[n];
      if (k && lines === null) { lines = k.lines; readAt = k.at; from = "kept"; }
    } finally {
      looking = false;
    }
    draw();
    if (from === "computer") opening = false;
  }

  // ctx: the thread the words were written for (begin() above). Another one opened while its pictures went has a
  // session of its own: nothing goes then (#4793's review)
  async function send(words, files, ctx) {
    if (!ctx.n) return false;
    if (t?.uid !== ctx.uid) {
      toast(`Not sent: another page opened before ${src.label(ctx.n)}'s picture was on the computer`, true);
      return true;      // the field is another thread's now: nothing comes back into it
    }
    const text = withPictures(words, files);
    // While it waits on a question, what is written answers it, as the desktop's PmPane.send (taskpm.js's answer)
    const answer = src.answer?.(t);
    if (answer) {
      if (!await answer(text)) return false;
      setTimeout(look, 1200);
      return true;
    }
    letGo();           // they show, whatever was selected (a held microphone's release is no click)
    sent.push(text);
    draw();
    te.follow();       // your own words: always to the end, and kept there as their picture's chip comes
    try {
      const r = await fetch(`${src.base(ctx.n)}/say`, { method: "POST", body: JSON.stringify({ text }),
        headers: { "Content-Type": "application/json", "X-Companion": "1" } });
      const got = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(got.error || `It didn't go (${r.status})`);
      if (got.queued) toast("Kept for the next turn");
      setTimeout(look, 1200);
      return true;
    } catch (e) {
      sent.splice(sent.indexOf(text), 1);
      draw();
      toast(e.message || "It didn't go", true);
      // back in the field, to send again (its pictures stay, sent already); not into another thread's opened meanwhile
      return t?.uid !== ctx.uid;
    }
  }

  log.addEventListener("nightdrive:unkept", () => draw({ reading: false }));
  el.addEventListener("click", e => {
    const b = e.target.closest("button[data-steps]");
    if (!b) return;
    const k = b.dataset.steps;
    open.has(k) ? open.delete(k) : open.add(k);
    draw({ still: true });
  });

  return {
    // Another task: its own lines (none yet, or as kept); the field's words stay only for the same task
    // session: its own in the sessions' state while it runs, null otherwise
    show(task, state, session = null) {
      const other = task.uid !== t?.uid;
      t = task; st = state || {}; asker = session;
      if (other) {
        letGo();
        lines = null; sig = ""; opening = true; from = ""; open.clear(); read.put(null); sent.length = 0; row.clear(); lastLook = 0;
        const k = kept()[src.key(t)];
        if (k) { lines = k.lines; readAt = k.at; from = "kept"; }
        if (halfWritten.has(t.uid)) row.restore({ words: halfWritten.get(t.uid), pics: [] });
        halfWritten.delete(t.uid);
      }
      draw();
      const every = ["working", "asking", "permission"].includes(st.kind) ? LIVE_MS : IDLE_MS;
      if (Date.now() - lastLook >= every) look();
    },
    // Where it is read, for a task opened from it (a #N): the lines themselves, the steps opened, the scroll and the
    // words and pictures half written. back(), once the page shows the same thread again, puts them there (#6058)
    place: () => ({ uid: t?.uid, lines, readAt, from, open: [...open], kept: read.now(), top: log.scrollTop, end: te.following(), draft: row.draft() }),
    back(was) {
      if (!was || !t || was.uid !== t.uid) return;
      if (was.lines) { lines = was.lines; readAt = was.readAt; from = was.from; opening = false; }
      for (const k of was.open) open.add(k);
      if (was.kept) read.put(was.kept);
      // the project manager's own is still there, as no other thread took its field
      const now = row.draft();
      if (!now.words && !now.pics.length) row.restore(was.draft);
      draw({ still: true, reading: !was.end });
      log.scrollTop = was.top;
      te.moved();
    },
    on: () => computerOn(),       // the page's buttons that are the computer's dim while it is off
    typing: row.typing,
    pin: te.pin,                  // to its end, when it was there: the page changed its size (keyboardpage.js)
  };
}

function when(ms) {
  if (!ms) return "";
  const d = new Date(ms), now = new Date();
  const time = clock(d);
  return d.toDateString() === now.toDateString() ? time : `${d.getDate()}.${d.getMonth() + 1}. ${time}`;
}

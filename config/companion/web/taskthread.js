// A task's conversation on its page in the Tasks view (#4199), as the desktop page's Thread: its session's lines
// (GET /api/tasks/N/thread, `tasks thread`), the steps kept quiet as in a session's view (steps.js), and a field to
// message Claude under them (POST /api/tasks/N/say, `tasks say`: the next turn, or the running one's next step, #4308; with no session
// yet it starts one), with pictures as the desktop's field takes them (msgpics.js: kept as the task's attachments, #4793). The conversation is the computer's alone: the app's copy through the Hub hasn't it. So the last
// one read of each task is kept on this device (KEEP), and with the computer off the page shows that, read only, with
// when it was read; a task never opened here while the computer was on says it is on the computer.
// A project manager's page (taskpm.js, #4982) is the same view on another source (PM below): `tasks pm show|say`.
import { esc, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { inApp } from "./off.js";
import { clock } from "./region.js";
import { logHTML } from "./steps.js";
import { icon } from "./icons.js";
import { messageHTML, messagePictures, withPictures } from "./msgpics.js";
import { line } from "./threadline.js";
import { toEnd } from "./toend.js";

const KEEP = "nightdrive.tasks.threads";   // localStorage: { number: { at, lines } }, the last KEPT tasks read
const KEPT = 12;
const KEEP_LINES = 300;      // the newest lines of each kept, their texts cut to KEEP_TEXT: localStorage is small
const KEEP_TEXT = 3000;
const LIVE_MS = 3000;        // how often an open page reads it again while its session works or asks
const IDLE_MS = 12000;       // and otherwise
const AT_END_PX = 40;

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
  placeholder: t => t.done ? "Message Claude: opens the task again…" : t.session ? "Message Claude…" : "Message Claude: starts the session…",
  label: k => `#${k}`,
};
export const PM = {
  key: t => t?.list ? "pm:" + t.list : "",
  base: k => `/api/pm/${encodeURIComponent(k.slice(3))}`,
  to: k => k,
  empty: t => t.session ? ["The project manager has said nothing yet.", ""]
    : ["No project manager yet.", "A message below starts it in the project's folder, as on the computer."],
  placeholder: t => t.session ? `Message ${t.name || "the project manager"}…` : "Message the project manager: starts it…",
  label: () => "the project manager",
};

function kept() { try { return JSON.parse(localStorage.getItem(KEEP) || "{}"); } catch { return {}; } }
function keep(n, lines) {
  const all = kept();
  delete all[n];
  all[n] = { at: Date.now(), lines: lines.slice(-KEEP_LINES).map(l => l.text?.length > KEEP_TEXT ? { ...l, text: l.text.slice(0, KEEP_TEXT) } : l) };
  const ns = Object.keys(all).sort((a, b) => all[a].at - all[b].at);
  while (ns.length > KEPT) delete all[ns.shift()];
  try { localStorage.setItem(KEEP, JSON.stringify(all)); } catch { /* full: the page goes on without it */ }
}

// The thread inside el (an element of the page's), for the task t ({number, session, done, …}) and its state st
export function threadView(el, src = TASK) {
  el.innerHTML = `<div class="tt-log"></div>
    <div class="tt-off" hidden></div>
    <div class="tt-write"><button class="tt-pic" aria-label="Picture">${icon("image-plus", 19)}</button>
      <textarea rows="1" enterkeyhint="enter" aria-label="Message Claude"></textarea>
      <button class="tt-go" aria-label="Send">${glyph("send-horizontal")}</button></div>`;
  const log = el.querySelector(".tt-log"), off = el.querySelector(".tt-off"), write = el.querySelector(".tt-write");
  const area = el.querySelector("textarea");
  toEnd(log);        // the round ↓ while you read back (#4952)
  const pics = messagePictures(write, el.querySelector(".tt-pic"), area, { to: () => src.to(src.key(t)) });
  let uploading = false;
  let t = null, st = {}, lines = null, readAt = 0, from = "", sig = "", lastLook = 0, looking = false;
  // Whether the thread's own request was last answered. Not GET /api/tasks/live's, which a computer may not answer
  // (a Companion without Tasks' lib beside it) while it answers this. In the app a computer that is off gets its 503
  // at once (AppScheme); in a browser the page came from the computer, so it is on until a request fails
  let reached = !inApp;
  const computerOn = () => reached;
  const open = new Set();          // the steps' folds opened
  const sent = [];                 // your words on their way, until the thread has them
  const atEnd = () => log.scrollHeight - log.scrollTop - log.clientHeight < AT_END_PX;

  function empty() {
    if (!src.key(t)) return src.empty(t);
    if (lines === null && !computerOn() && lastLook) return ["The conversation is on the computer", "It shows here when the computer is on."];
    if (lines === null) return ["", "Loading…"];
    return src.empty(t);
  }

  function draw(force = false) {
    if (!t) return;
    const live = st.kind === "working" || st.kind === "permission";
    const mine = sent.map(w => `<div class="msg you sending">${messageHTML(w)}</div>`).join("");
    let html = lines?.length ? logHTML(lines, { live, open, text: line }) : "";
    if (!html) {
      const [a, b] = empty();
      html = `<div class="tt-empty">${a ? `<b>${esc(a)}</b>` : ""}${b ? `<span>${esc(b)}</span>` : ""}</div>`;
    }
    html += mine;
    const on = computerOn() && !!src.key(t);
    off.hidden = on || !lines;
    off.innerHTML = from === "kept" ? `${glyph("cloud-off")}<span>The computer is off · as read ${esc(when(readAt))}</span>` : "";
    write.hidden = !on;
    area.placeholder = src.placeholder(t);
    if (html === sig && !force) return;
    const end = !sig || atEnd();
    sig = html;
    log.innerHTML = html;
    if (end) log.scrollTop = log.scrollHeight;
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
  }

  async function send() {
    const words = area.value.trim();
    if ((!words && !pics.count()) || !src.key(t) || uploading) return;
    if (pics.busy()) return toast("A picture is still being made ready");
    // The pictures first: the message names them by the paths the computer kept them at. The field waits meanwhile
    // (words typed then would be lost), and the message goes to the task it was written for, or not at all: another
    // task opened during the upload has a session of its own (#4793's review)
    const n = src.key(t), uid = t.uid;
    let text = words;
    if (pics.count()) {
      uploading = true;
      area.readOnly = true;
      try {
        text = withPictures(words, await pics.send());
      } catch (e) {
        return toast(e.message || "The picture didn't go", true);
      } finally {
        uploading = false;
        area.readOnly = false;
      }
      if (t?.uid !== uid) return toast(`Not sent: another page opened before ${src.label(n)}'s picture was on the computer`, true);
    }
    // While it waits on a question, what is written answers it, as the desktop's PmPane.send (taskpm.js's answer)
    const answer = src.answer?.(t);
    if (answer) {
      if (!await answer(text)) return;
      pics.clear();
      area.value = "";
      fit();
      return setTimeout(look, 1200);
    }
    pics.clear();
    area.value = "";
    fit();
    sent.push(text);
    draw();
    log.scrollTop = log.scrollHeight;
    try {
      const r = await fetch(`${src.base(n)}/say`, { method: "POST", body: JSON.stringify({ text }),
        headers: { "Content-Type": "application/json", "X-Companion": "1" } });
      const got = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(got.error || `It didn't go (${r.status})`);
      if (got.queued) toast("Kept for the next turn");
      setTimeout(look, 1200);
    } catch (e) {
      sent.splice(sent.indexOf(text), 1);
      if (!area.value) area.value = text;       // back in the field, to send again (its pictures as their lines)
      fit();
      draw();
      toast(e.message || "It didn't go", true);
    }
  }

  // As tall as its words, up to about eight lines
  const fit = () => { area.style.height = "0px"; area.style.height = `${Math.min(area.scrollHeight + 2, 200)}px`; };
  area.addEventListener("input", fit);
  el.querySelector(".tt-go").addEventListener("click", send);
  el.addEventListener("click", e => {
    const b = e.target.closest("button[data-steps]");
    if (!b) return;
    const k = b.dataset.steps, top = log.scrollTop;
    open.has(k) ? open.delete(k) : open.add(k);
    draw(true);
    log.scrollTop = top;
  });

  return {
    // Another task: its own lines (none yet, or as kept); the field's words stay only for the same task
    show(task, state) {
      const other = task.uid !== t?.uid;
      t = task; st = state || {};
      if (other) {
        lines = null; sig = ""; from = ""; open.clear(); sent.length = 0; area.value = ""; fit(); lastLook = 0;
        pics.clear();
        const k = kept()[src.key(t)];
        if (k) { lines = k.lines; readAt = k.at; from = "kept"; }
      }
      draw();
      const every = ["working", "asking", "permission"].includes(st.kind) ? LIVE_MS : IDLE_MS;
      if (Date.now() - lastLook >= every) look();
    },
    focus() { area.focus(); },
    on: () => computerOn(),       // the page's buttons that are the computer's dim while it is off
    typing: () => document.activeElement === area,
  };
}

function when(ms) {
  if (!ms) return "";
  const d = new Date(ms), now = new Date();
  const time = clock(d);
  return d.toDateString() === now.toDateString() ? time : `${d.getDate()}.${d.getMonth() + 1}. ${time}`;
}

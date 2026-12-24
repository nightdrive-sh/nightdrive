// The sessions as the computer last left them (#4073, protocol.md › The snapshot). With the computer off, Nightdrive's
// iOS app has its last snapshot from the Hub (GET /app/snapshot/<host>, the app's own answer from its copy): the
// tiles show in place of Sessions, dimmed, with the time they were read. Read only: no Answer, no Stop, as nothing
// runs to take them; a tap on a Tasks run's tile opens its task in Tasks. When the computer is back, the live tiles
// are again what shows. In a browser (the page came from the computer) there is no snapshot to ask for.
import { esc, get, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { icon } from "./icons.js";
import { ASKS } from "./act.js";
import { inTask, mark, plain } from "./sessions.js";
import { onOff, when } from "./off.js";

const LOOK_MS = 30000;      // how often the copy is asked again while the computer is off: the app syncs it meanwhile

const live = document.querySelector(".sessions");
const box = document.createElement("section");
box.className = "snap";
box.setAttribute("aria-label", "Claude Code sessions, as last seen");
box.hidden = true;
live.after(box);

let off = false, host = "", timer = null, shown = "";

// The text a tile shows: what it asks, or its last line
function body(s) {
  if (s.permission) {
    const p = s.permission;
    return p.what ? `<div class="code">${esc(p.tool)}: ${esc(p.what)}</div>`
                  : `<div class="say">${esc(p.tool)} asks for permission</div>`;
  }
  if (s.question?.questions?.length) {
    const q = s.question.questions[0], more = s.question.questions.length - 1;
    const options = (q.options || []).map(o => `<li>${esc(o.label)}</li>`).join("");
    return `<div class="say">${esc(plain(q.question))}${more > 0 ? ` <span class="more-q">+${more} more</span>` : ""}
      ${options ? `<ul class="snap-options">${options}</ul>` : ""}</div>`;
  }
  if (s.asks) return `<div class="say">${ASKS}</div>`;
  if (!s.last) return "";
  return s.state === "working" ? `<div class="code quiet">${esc(s.last)}</div>` : `<div class="say">${esc(plain(s.last))}</div>`;
}

function tile(s) {
  const [glyph, colour] = mark(s);
  const asks = s.state === "permission" || s.question || s.asks;
  const task = s.task > 0 ? s.task : 0;
  return `<article class="tile${asks ? " ask" : s.done && !s.pm ? " done" : ""}"${task ? ` data-task="${task}"` : ""}>
    <div class="head"><span style="color:${colour}">${glyph}</span>
      <span class="name">${esc(s.name || s.project)}</span>${inTask(s)}</div>
    ${body(s)}
    <div class="fill"></div>
    <div class="row snap-foot"><span>${esc(s.project || "")}</span>
      ${task ? `<span class="spacer"></span><span class="snap-task">#${task}${icon("chevron-right", 16)}</span>` : ""}</div>
  </article>`;
}

function render(snap) {
  const has = off && !!snap && Array.isArray(snap.sessions);
  document.body.classList.toggle("has-snap", has);
  box.hidden = !has;
  if (!has) { shown = ""; return; }
  const note = `<div class="snap-note">${icon("clock", 16)}<span>As it was at ${esc(when(snap.at))}</span></div>`;
  const tiles = snap.sessions.length ? snap.sessions.map(tile).join("")
    : '<div class="empty">No Claude Code sessions were open.</div>';
  const html = note + tiles;
  if (html !== shown) { rewrite(box, html); shown = html; }
}

async function look() {
  clearTimeout(timer);
  if (!off) return;
  let snap = null;
  if (host) {
    try { snap = await get(`/app/snapshot/${encodeURIComponent(host)}`); } catch { snap = null; }
    if (!snap || snap.error) snap = null;
  }
  if (!off) return;
  render(snap);
  timer = setTimeout(look, LOOK_MS);
}

onOff((on, name) => {
  off = on;
  host = name || "";
  if (on) look(); else { clearTimeout(timer); render(null); }
});

// A Tasks run's tile opens its task in Tasks' view (tasks.js takes the event); without that view, it says which
box.addEventListener("click", e => {
  const t = e.target.closest("[data-task]");
  if (!t) return;
  const n = Number(t.dataset.task);
  const ev = new CustomEvent("nightdrive:open-task", { detail: { number: n }, cancelable: true });
  if (window.dispatchEvent(ev)) toast(`#${n} is in Tasks`);
});

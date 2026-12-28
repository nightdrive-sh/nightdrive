// Your words on their way into a session (pending.js), at the end of its view (detail.js): faded while they go, and
// when they didn't get there, in the danger colour with why, Send again (the same words, the same way) and × to drop them.
// Ones Claude Code took that its log still lacks (late: a command such as /clear leaves none) say so, with × alone.
import { esc } from "./api.js";
import { messageHTML } from "./msgpics.js";
import { isRun } from "./taskrefs.js";
import { taskWords, yourWords } from "./threadline.js";
import { icon } from "./icons.js";
import { forget, pending } from "./pending.js";

export function pendingHTML(id) {
  const said = isRun(id) ? taskWords : text => messageHTML(text, yourWords);
  const drop = p => `<button class="drop" data-forget="${p.key}" aria-label="Remove">${icon("x", 16)}</button>`;
  // no line breaks between the parts: a bubble keeps them (white-space: pre-wrap)
  const note = (p, words, buttons) => `<div class="msg you${p.failed ? " failed" : ""}">${said(p.text)}` +
    `<div class="why">${words}</div><div class="undelivered">${buttons}${drop(p)}</div></div>`;
  return pending(id).map(p => p.failed
    ? note(p, `<b>Didn't get there</b>${p.why ? `<br>${esc(p.why)}` : ""}`,
           p.final ? "" : `<button class="pill" data-resend="${p.key}">${icon("send", 14)}Send again</button>`)
    : p.late ? note(p, "Claude Code took it, but its log doesn't show it", "")
    : `<div class="msg you sending" aria-label="Sending">${said(p.text)}</div>`).join("");
}

// A click on a failed one's buttons; true when it was one. send(id, words) as compose.js's.
export function pendingClick(e, id, send) {
  const again = e.target.closest("button[data-resend]");
  const drop = e.target.closest("button[data-forget]");
  const key = again?.dataset.resend || drop?.dataset.forget;
  if (!key) return false;
  const p = pending(id).find(x => x.key === key);
  if (drop || !p) forget(id, key);
  else send(id, p.text);
  return true;
}

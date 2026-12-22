// Web kit: ClaudePermit (config/companion/kit/README.md)
// What a session waits for you to allow or answer, over the field as the desktop's card (kit/ClaudePermit.qml): the
// request with Deny and Allow, or the question with its choices (question.js). In a session's own view (detail.js) and
// over a task's or a project manager's conversation (taskthread.js, #5765). Its buttons are act.js's (data-act).
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { act, kindLine, sessionButton } from "./act.js";
import { keepScroll, questionClick, questionHTML } from "./question.js";

// Whether it waits on something answered here; not a question only its terminal shows (act.js ASKS)
export const asksHere = s => !!s && (s.state === "permission" && !!s.permission || !!s.question);

// s: the session in the state. end: a button of the view's own at the row's start (a session's End)
export function askHTML(s, end = "") {
  if (s.state !== "permission") return `${questionHTML(s)}${end}`;
  const p = s.permission;
  // Review: the request whole before its Allow (permission.js); none: too long to show here
  return `<div class="code">${esc(p.tool)}${p.what ? ": " + esc(p.what) : ""}</div>${end}
      ${p.allow ? "" : '<span class="meta">[Too long to show here whole: answer it at the computer]</span>'}
      ${p.allow && !p.review ? kindLine(p) : ""}<span class="spacer"></span>
      <button class="pill" data-act="deny" data-request="${esc(p.request)}">Deny</button>
      ${p.allow && !p.review ? sessionButton(p) : ""}
      ${p.review ? `<button class="pill main" data-act="review">${icon("shield", 16)}Review</button>`
        : p.allow ? `<button class="pill main" data-act="allow" data-request="${esc(p.request)}">${icon("check", 16, 2.2)}Allow</button>` : ""}`;
}

// The card's HTML into box, a question's panel kept where you scrolled it: a pick redraws it in place, so the next
// state draws it again here (#3138)
export function drawAsk(box, html) {
  const qs = box.querySelector(".qs");
  const was = qs && [qs.scrollTop, qs.dataset.request];
  box.innerHTML = html;
  if (was) keepScroll(...was, box);
}

// The card after el (a conversation's Working line), where the field stays under it; returns show(session or null)
export function askCard(el) {
  const box = document.createElement("div");
  box.className = "dfoot tt-ask";       // a session's view's footer, whose card it is (app.css, question.css)
  box.hidden = true;
  el.after(box);
  let id = "", sig = "";
  box.addEventListener("click", e => {
    if (questionClick(e)) return;
    const b = e.target.closest("button[data-act]");
    if (b) act(id, b.dataset.act, b);
  });
  return s => {
    const on = asksHere(s), html = on ? askHTML(s) : "";
    id = on ? s.id : "";
    box.hidden = !on;
    if (html === sig) return;
    sig = html;
    drawAsk(box, html);
  };
}

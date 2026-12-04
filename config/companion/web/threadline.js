// A line of a Claude conversation as HTML (steps.js's text), for a session's own view (detail.js) and a task's page
// (taskthread.js, #4199): Claude's texts are Markdown; your prompts are shown as they are, the steps by steps.js.
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { markdown } from "./markdown.js";

// Another session's message (transcript.said_line's "from", #3938) came in your turn but isn't yours: a card with who
// sent it, written by a Claude so Markdown too. Its #N is a chip as in Tasks, which isn't here to open it.
// Folded to one line by default, as in Tasks (SessionMessage.qml, #4415): a run's report is there to say it was sent,
// the reply after it says what matters. A tap opens it whole, a tap on its head folds it again. The views draw their
// lines anew as they change, so which ones are open is kept here, by who sent it and how it begins.
const opened = new Set();

export function line(e) {
  if (e.role === "user" && e.from) return fromHTML(e);
  if (e.role === "user") return `<div class="msg you">${esc(e.text)}</div>`;
  return `<div class="msg claude md">${markdown(e.text)}</div>`;
}

function fromHTML(e) {
  const f = e.from;
  const who = f.kind === "task" ? "Message from session"
    : f.kind === "pm" ? `Message from ${f.project || "the project"}'s project manager`
    : f.name ? `Message from session “${f.name}”` : "Message from another session";
  const chip = f.kind === "task" && f.task ? `<span class="chip">#${f.task}</span>` : "";
  const title = f.title ? `<span class="title">${esc(f.title)}</span>` : "";
  const key = keyOf(e), open = opened.has(key);
  return `<div class="msg from${open ? " open" : ""}" data-from="${key}" role="button" tabindex="0" aria-expanded="${open}">`
    + `<div class="from-head">${icon("bot", 15)}<b>${esc(who)}</b>${chip}${title}`
    + `<span class="first">${esc(firstLine(e.text))}</span><span class="fold">${icon("chevron-down", 14)}</span></div>`
    + `<div class="md">${markdown(e.text)}</div></div>`;
}

// The text's first line as plain words: the Markdown marks it may start with or hold left out
function firstLine(text) {
  const l = (String(text || "").split("\n").find(x => x.trim()) || "").trim();
  return l.replace(/^(#{1,6}\s+|[-*+>]\s+|\d+[.)]\s+)/, "").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/(\*\*|__|`)/g, "");
}

// A short hash of who sent it and how it begins: an attribute's value, whatever the text holds
function keyOf(e) {
  const s = `${e.from.kind || ""}${e.from.task || ""}|${String(e.text || "").slice(0, 200)}`;
  let h = 5381;
  for (let i = 0; i < s.length; i++) h = (h * 33 + s.charCodeAt(i)) | 0;
  return (h >>> 0).toString(36);
}

function toggle(card) {
  const k = card.dataset.from, open = !opened.has(k);
  open ? opened.add(k) : opened.delete(k);
  card.classList.toggle("open", open);
  card.setAttribute("aria-expanded", String(open));
}

// Folded, a tap anywhere on it opens it; open, only its head folds it, so its text can be selected and its links followed
document.addEventListener("click", e => {
  const card = e.target.closest?.(".msg.from[data-from]");
  if (!card || (card.classList.contains("open") && !e.target.closest(".from-head"))) return;
  if (e.target.closest("a")) return;
  toggle(card);
});
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" && e.key !== " ") return;
  const card = e.target.closest?.(".msg.from[data-from]");
  if (!card || e.target !== card) return;
  e.preventDefault();
  toggle(card);
});

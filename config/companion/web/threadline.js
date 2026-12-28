// Web kit: ClaudeThread (config/companion/kit/README.md)
// A line of a Claude conversation as HTML (steps.js's text), for a session's own view (detail.js) and a task's page
// (taskthread.js, #4199): Claude's texts are Markdown; your prompts are shown as they are, their pictures small under
// them (msgpics.js, #4793, #6091), the steps by steps.js. The pictures Claude names are thumbnails under its text (namedpics.js).
import { addedHTML } from "./addedcard.js";
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { markdown } from "./markdown.js";
import { messageHTML } from "./msgpics.js";
import { namedHTML } from "./namedpics.js";
import { linked } from "./taskrefs.js";
import { linkAddresses } from "./weblinks.js";

// Another session's message (transcript.said_line's "from", #3938) came in your turn but isn't yours: a card with who
// sent it, written by a Claude so Markdown too. Its #N is a chip as in Tasks, which isn't here to open it.
// Folded to one line by default, as in Tasks (SessionMessage.qml, #4415): a run's report is there to say it was sent,
// the reply after it says what matters. Folded, its head is who sent it and the task's title, without the text's first
// line, which made it too full (#4495). A tap opens it whole, a tap on its head folds it again. The views draw their
// lines anew as they change, so which ones are open is kept here, by who sent it and how it begins.
// A run's first prompt (from.kind "prompt", #5383) is such a card too, as in Tasks (SessionMessage.qml): Do task or
// Create plan, the task's #N and title, and its note's first lines folded; the instructions every run gets only opened.
const opened = new Set();

const plain = html => html;

export const line = e => lineHTML(e, plain);
// A task's or a project manager's: the tasks' #N in it are links (taskrefs.js, #6058), as in the desktop's Thread
export const taskLine = e => lineHTML(e, linked);
// An address you wrote opens too, as on the desktop (kit/ClaudeSaid.qml, #3984); the rest of your words stay as typed
export const yourWords = words => linkAddresses(esc(words));
// Your words in one, also those still on their way (taskthread.js, pendingview.js): they look the same once there
export const taskWords = (text, pics) => messageHTML(text, words => linked(yourWords(words)), pics);

function lineHTML(e, refs) {
  if (e.kind === "added" && e.from?.kind === "added") return addedHTML(e);
  if (e.role === "user" && e.from) return fromHTML(e, refs);
  if (e.role === "user") return `<div class="msg you">${refs === linked ? taskWords(e.text, e.pics) : messageHTML(e.text, yourWords, e.pics)}</div>`;
  return `<div class="msg claude md">${refs(markdown(e.text))}${namedHTML(e.pics)}</div>`;
}

function fromHTML(e, refs) {
  const f = e.from;
  const prompt = f.kind === "prompt";
  const who = prompt ? (f.verb === "Plan" ? "Create plan" : "Do task")
    : f.kind === "task" ? "Message from session"
    : f.kind === "pm" ? `Message from ${f.project || "the project"}'s project manager`
    : f.name ? `Message from session “${f.name}”` : "Message from another session";
  const chip = (f.kind === "task" || prompt) && f.task ? `<span class="chip">#${f.task}</span>` : "";
  const title = f.title ? `<span class="title">${esc(f.title)}</span>` : "";
  const key = keyOf(e), open = opened.has(key);
  return `<div class="msg from${open ? " open" : ""}" data-from="${key}" role="button" tabindex="0" aria-expanded="${open}">`
    + `<div class="from-head">${icon(prompt ? (f.verb === "Plan" ? "lightbulb" : "play") : "bot", 15)}<b>${esc(who)}</b>${chip}${title}`
    + `<span class="fold">${icon("chevron-down", 14)}</span></div>`
    + (prompt && f.note ? `<div class="note">${esc(f.note.replace(/\n\s*\n/g, "\n"))}</div>` : "")
    + `<div class="md">${refs(markdown(e.text))}</div></div>`;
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

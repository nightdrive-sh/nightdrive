// A line of a Claude conversation as HTML (steps.js's text), for a session's own view (detail.js) and a task's page
// (taskthread.js, #4199): Claude's texts are Markdown; your prompts are shown as they are, the steps by steps.js.
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { markdown } from "./markdown.js";

// Another session's message (transcript.said_line's "from", #3938) came in your turn but isn't yours: a card with who
// sent it, written by a Claude so Markdown too. Its #N is a chip as in Tasks, which isn't here to open it.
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
  return `<div class="msg from"><div class="from-head">${icon("bot", 15)}<b>${esc(who)}</b>${chip}${title}</div>`
    + `<div class="md">${markdown(e.text)}</div></div>`;
}

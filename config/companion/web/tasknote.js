// The note's side of a task's page (#4199), as the desktop's NoteView: the note as Markdown under its heading with
// Edit, its boxes (- [ ] …) ticked with a tap, a task's #N a link to it; then the tasks inside it (InnerList) as the
// list's rows, open ones first in their order, and a line to add one. Its HTML only: taskpage.js takes the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { codeBlock, markdown } from "./markdown.js";
import { boxed } from "./notebox.js";
import { taskRow } from "./taskrow.js";

// The note with its boxes as buttons (notebox.js) and its #N as
// links (data-number), outside tags, code and links
function noteHtml(note) {
  let html = boxed(markdown(note, 0));
  let skip = 0;
  html = html.split(/(<[^>]+>)/).map(part => {
    if (part.startsWith("<")) {
      if (/^<(a|code|pre)\b/.test(part)) skip++;
      else if (/^<\/(a|code|pre)>/.test(part)) skip = Math.max(0, skip - 1);
      return part;
    }
    return skip ? part : part.replace(/(^|[^\w&#])#(\d{1,6})\b/g, '$1<button class="tp-ref" data-number="$2">#$2</button>');
  }).join("");
  return html;
}

// The steps the user does themselves (tasks_edit step), at the note's top as the desktop's UserSteps: each with its
// command to copy (#6031). Shown only: they are ticked on the computer, or with the task's Done, which asks about them
function stepsHtml(steps) {
  if (!steps?.length) return "";
  return `<div class="tp-sec"><span>Yours to do</span></div><div class="tp-steps md">${steps.map(s =>
    `<div class="tp-step${s.done ? " on" : ""}">${glyph(s.done ? "check" : "circle-small")}<div><span>${esc(s.text)}</span>${s.cmd ? codeBlock(s.cmd, "cmd") : ""}</div></div>`).join("")}</div>`;
}

// m: the view's model (taskstatus.js), t its row of the task
export function noteSide(t, m) {
  const note = t.note || "";     // as it is: a box is ticked by its line
  const kids = m.rows.filter(r => r.parent === t.id)
    .sort((a, b) => (a.shownDone - b.shownDone) || (a.order || 0) - (b.order || 0));
  const lists = Object.fromEntries(m.lists.map(l => [l.id, l]));
  const done = kids.filter(r => r.shownDone).length;
  const inner = kids.map(r => taskRow({ ...r, depth: 0, inside: null }, m.states[r.id] || {},
    { kind: "list", showList: false, open: false, list: lists[r.list_id], now: Date.now() })).join("");
  return `${stepsHtml(t.steps)}<div class="tp-sec"><span>Note</span><button class="tp-edit">${glyph("pencil")}<span>Edit</span></button></div>
    ${note.trim() ? `<div class="tp-note md">${noteHtml(note)}</div>`
           : `<button class="tp-nonote">No note yet. Write one, or ask Claude for a plan on the computer.</button>`}
    <div class="tp-sec tp-insec"><span>Tasks inside</span>${kids.length ? `<em>${done}/${kids.length}</em>` : ""}</div>
    <div class="tp-inner">${inner}</div>
    <button class="tp-addin">${glyph("plus")}<span>Add a task inside</span></button>`;
}

// The note's side of a task's page (#4199), as the desktop's NoteView: the note as Markdown under its heading with
// Edit, its boxes (- [ ] …) ticked with a tap, a task's #N a link to it; then the tasks inside it (InnerList) as the
// list's rows, open ones first in their order, and a line to add one. Its HTML only: taskpage.js takes the taps.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";
import { markdown } from "./markdown.js";
import { taskRow } from "./taskrow.js";

const BOX = /^(\s*[-*+]\s+)\[([ xX])\](?=\s)/;

// The note with its boxes as buttons (data-box: their place in the note, counted as box() counts them) and its #N as
// links (data-number), outside tags, code and links
function noteHtml(note) {
  let k = 0;
  let html = markdown(note).replace(/<li>\[([ xX])\](\s)/g, (_, x, sp) => {
    const on = x !== " ";
    return `<li class="tp-boxed${on ? " on" : ""}"><button class="tp-box" data-box="${k++}" aria-label="${on ? "Untick" : "Tick"}">${glyph(on ? "square-check" : "square")}</button>${sp}`;
  });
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

// The note with its k-th box ticked or unticked, for the edit
export function toggledBox(note, k) {
  let n = -1, fenced = false;
  return String(note || "").split("\n").map(l => {
    if (/^\s*(```|~~~)/.test(l)) fenced = !fenced;
    if (fenced || !BOX.test(l) || ++n !== k) return l;
    return l.replace(BOX, (_, a, x) => `${a}[${x === " " ? "x" : " "}]`);
  }).join("\n");
}

// m: the view's model (taskstatus.js), t its row of the task
export function noteSide(t, m) {
  const note = (t.note || "").trim();
  const kids = m.rows.filter(r => r.parent === t.id)
    .sort((a, b) => (a.shownDone - b.shownDone) || (a.order || 0) - (b.order || 0));
  const lists = Object.fromEntries(m.lists.map(l => [l.id, l]));
  const done = kids.filter(r => r.shownDone).length;
  const inner = kids.map(r => taskRow({ ...r, depth: 0, inside: null }, m.states[r.id] || {},
    { kind: "list", showList: false, open: false, list: lists[r.list_id], now: m.now })).join("");
  return `<div class="tp-sec"><span>Note</span><button class="tp-edit">${glyph("pencil")}<span>Edit</span></button></div>
    ${note ? `<div class="tp-note md">${noteHtml(note)}</div>`
           : `<button class="tp-nonote">No note yet. Write one, or ask Claude for a plan on the computer.</button>`}
    <div class="tp-sec tp-insec"><span>Tasks inside</span>${kids.length ? `<em>${done}/${kids.length}</em>` : ""}</div>
    <div class="tp-inner">${inner}</div>
    <button class="tp-addin">${glyph("plus")}<span>Add a task inside</span></button>`;
}

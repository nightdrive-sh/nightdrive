// A note in the Notes view (#4074), as the desktop's NoteView with touch's own way to write: the note reads as Markdown
// under its title (notemd.js), a task box ticks with a tap, a #tag picks the tag; Edit gives its Markdown whole in a
// field, heading and all, saved by itself a moment after the typing stops and when it is left (Done, Back, another
// note). As on the desktop:
// - a save is only over the text it began from (expect: its MD5): one made elsewhere meanwhile (the window, Claude,
//   another device) isn't written over. The pane says so and offers Keep mine or Keep theirs; left without picking,
//   what was written goes into a new note, "Title (not saved)";
// - a note written in is named after its title once it is left (refile), if its file was named after the title it had;
// - New writes a note that isn't anywhere until it has words: its first save makes it, named after its heading.
import { ask, esc, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { readNote, refile, save as saveNote, titleOf, trash, when } from "./notedata.js";
import { noteHtml } from "./notemd.js";
import { toggledBox } from "./tasknote.js";

const SAVE_MS = 1200;       // the pause in typing that saves (NoteEditor.qml's own is about this)

let pane = null, hooks = {};
let cur = null;             // { id, was, text, md5, modified, folder, editing, dirty, isNew, wrote, conflict, state }
let chain = Promise.resolve();
let timer = 0;

// hooks: saved(note) the list should read again; gone() the note is no more (trashed); back() leaves it; tag(name)
export function initNotePage(el, h) {
  pane = el;
  hooks = h;
  pane.addEventListener("click", click);
  pane.addEventListener("input", e => {
    if (!cur || !e.target.matches(".ntext")) return;
    cur.dirty = true;
    state("");
    clearTimeout(timer);
    timer = setTimeout(save, SAVE_MS);
  });
}

export const current = () => cur;
export const busy = () => !!cur && (cur.editing || cur.dirty || !!cur.conflict);

export async function openNote(id) {
  const note = await readNote(id);
  cur = { id: note.id, was: note.title, text: note.text, md5: note.md5, modified: note.modified, folder: note.folder,
          editing: false, dirty: false, isNew: false, wrote: false, conflict: null, state: "" };
  render();
  return cur;
}

// A note not yet anywhere, in folder, to write at once
export function newNote(folder) {
  cur = { id: "", was: "", text: "# ", md5: "", modified: "", folder: folder || "", editing: false, dirty: false,
          isNew: true, wrote: false, conflict: null, state: "" };
  render();
  edit(true);
}

// The note as it is now elsewhere (the list's look saw it change), unless it is being written in here
export async function reread() {
  if (!cur || cur.isNew || busy()) return;
  const id = cur.id;
  try {
    const note = await readNote(id);
    if (cur?.id !== id || busy() || note.md5 === cur.md5) return;
    Object.assign(cur, { text: note.text, md5: note.md5, modified: note.modified, was: note.title });
    render();
  } catch { /* gone: the list says so */ }
}

// Leaving the note (another one, Back, the view closed): its last text saved, a conflict left unpicked kept as a note
// of its own, the file named after its title. Returns the note's id now ("" for none)
export async function leave() {
  clearTimeout(timer);
  const c = cur;
  if (!c) return "";
  if (c.editing) c.text = pane.querySelector(".ntext")?.value ?? c.text;
  await save();
  if (c.conflict) {
    const title = `${titleOf(c.text, c.id)} (not saved)`;
    try {
      const kept = await saveNote({ folder: c.folder, text: retitled(c.text, title) });
      toast(`Kept what you wrote as “${kept.title}”`);
    } catch (e) { toast(e.message, true); }
    c.conflict = null;
  }
  await renamed(c);
  if (cur === c) cur = null;
  return c.id;
}

function retitled(text, title) {
  const lines = text.split("\n");
  const i = lines.findIndex(l => l.trim());
  if (i >= 0 && /^#{1,6}[ \t]+/.test(lines[i])) { lines[i] = lines[i].replace(/^(#{1,6})[ \t]+.*$/, `$1 ${title}`); return lines.join("\n"); }
  return `# ${title}\n\n${text}`;
}

async function renamed(c) {
  if (!c.wrote || c.isNew || !c.id) return;
  c.wrote = false;
  try {
    const n = await refile(c.id, c.was);
    c.id = n.id;
    c.was = n.title;
  } catch { /* keeps its name: nothing lost */ }
}

// Saves one after another: a save waits for the one before, and takes the text as it is when its turn comes
function save() {
  clearTimeout(timer);
  chain = chain.then(saveNow, saveNow);
  return chain;
}

async function saveNow() {
  const c = cur;
  if (!c || !c.dirty || c.conflict) return;
  const text = c.editing ? pane.querySelector(".ntext")?.value ?? c.text : c.text;
  if (c.isNew && !text.replace(/^\s*#{0,6}\s*/, "").trim()) return;      // nothing written yet: nothing made
  c.dirty = false;
  state("Saving…");
  try {
    if (c.isNew) {
      const n = await saveNote({ folder: c.folder, text });
      Object.assign(c, { isNew: false, id: n.id, was: n.title, md5: n.md5, modified: n.modified, folder: n.folder });
    } else {
      const n = await saveNote({ id: c.id, text, expect: c.md5 });
      Object.assign(c, { md5: n.md5, modified: n.modified, wrote: true });
    }
    c.text = text;
    state("Saved");
    hooks.saved?.(c);
    if (!c.editing) render();
    else renderHead();
  } catch (e) {
    c.dirty = true;
    if (e.status === 409 && e.note) {
      c.conflict = e.note;
      state("");
      renderHead();
    } else {
      state(e.message || "Not saved", true);
    }
  }
}

function state(text, bad = false) {
  if (!cur) return;
  cur.state = text;
  const el = pane.querySelector(".nstate");
  if (el) { el.textContent = text; el.classList.toggle("bad", bad); }
}

function edit(on) {
  if (!cur) return;
  if (!on && cur.editing) {
    cur.text = pane.querySelector(".ntext").value;
    cur.editing = false;
    save().then(() => renamed(cur || {})).then(() => cur && !cur.editing && (render(), hooks.saved?.(cur)));
    render();
    return;
  }
  cur.editing = on;
  render();
  if (on) {
    const ta = pane.querySelector(".ntext");
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  }
}

// MARK: Drawing

function headHtml() {
  const c = cur;
  const title = c.isNew ? titleOf(pane.querySelector(".ntext")?.value ?? c.text) || "New note"
                        : titleOf(c.editing ? pane.querySelector(".ntext")?.value ?? c.text : c.text, c.id);
  const where = [c.folder || "Notes", c.modified ? when(c.modified) : c.isNew ? "Not saved yet" : ""].filter(Boolean);
  return `<button class="close nback" aria-label="Back to the notes">${icon("chevron-left", 20)}</button>
    <div class="who"><b>${esc(title || "Untitled")}</b><span>${esc(where.join(" · "))}</span></div>
    <span class="spacer"></span>
    ${c.isNew ? "" : `<button class="pill ntrash" aria-label="Move to the trash">${glyph("trash-2")}</button>`}
    <button class="pill main nedit">${glyph(c.editing ? "check" : "pencil")}<span>${c.editing ? "Done" : "Edit"}</span></button>`;
}

function conflictHtml() {
  return cur.conflict ? `<div class="nconflict"><span>This note was saved elsewhere while you wrote in it.</span>
      <button class="pill" data-keep="theirs">Keep theirs</button><button class="pill main" data-keep="mine">Keep mine</button></div>` : "";
}

function renderHead() {
  if (!cur) return;
  pane.querySelector(".nhead").innerHTML = headHtml();
  pane.querySelector(".nconf").innerHTML = conflictHtml();
}

export function render() {
  if (!pane) return;
  if (!cur) { pane.innerHTML = ""; return; }
  const c = cur;
  const keep = c.editing ? pane.querySelector(".ntext") : null;
  if (keep) return renderHead();
  pane.innerHTML = `<div class="nhead"></div><div class="nconf"></div>
    <div class="nbody${c.editing ? " editing" : ""}">${c.editing
      ? `<textarea class="ntext" spellcheck="true" autocapitalize="sentences" aria-label="The note's Markdown"></textarea>`
      : `<div class="md nmd">${noteHtml(c.text, c.folder) || '<p class="nempty">Nothing written yet.</p>'}</div>`}</div>
    <div class="nstate${c.state && !["Saved", "Saving…"].includes(c.state) ? " bad" : ""}">${esc(c.state)}</div>`;
  // As a value, not inside the tag: the parser would drop a first line break
  if (c.editing) pane.querySelector(".ntext").value = c.text;
  renderHead();
}

// MARK: Taps

async function click(e) {
  if (!cur) return;
  if (e.target.closest(".nback")) return hooks.back?.();
  if (e.target.closest(".nedit")) return edit(!cur.editing);
  const box = e.target.closest(".tp-box");
  if (box) {
    cur.text = toggledBox(cur.text, Number(box.dataset.box));
    cur.dirty = true;
    render();
    return save();
  }
  const tag = e.target.closest(".ntag");
  if (tag) return hooks.tag?.(tag.dataset.tag);
  const keep = e.target.closest("[data-keep]");
  if (keep && cur.conflict) {
    const theirs = cur.conflict;
    cur.conflict = null;
    if (keep.dataset.keep === "mine") {
      cur.md5 = theirs.md5;
      cur.dirty = true;
      renderHead();
      return save();
    }
    Object.assign(cur, { text: theirs.text, md5: theirs.md5, modified: theirs.modified, dirty: false });
    const ta = pane.querySelector(".ntext");
    if (ta) ta.value = theirs.text;
    return render();
  }
  if (e.target.closest(".ntrash")) {
    const c = cur;
    if (!(await ask("Move to the trash?", `“${titleOf(c.text, c.id)}” goes to the computer's trash, where Files puts it back.`, "Move to the trash", true))) return;
    try {
      clearTimeout(timer);
      await trash(c.id);
      toast("Moved to the trash");
      if (cur === c) cur = null;
      hooks.gone?.(c.id);
    } catch (err) {
      toast(err.message, true);
    }
  }
}

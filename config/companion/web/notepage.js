// A note in the Notes view (#4074), as the desktop's NoteView with touch's own way to write: the note reads as Markdown
// under its title (notemd.js), a task box ticks with a tap, a #tag picks the tag; Edit gives its Markdown whole in a
// field, heading and all, saved by itself a moment after the typing stops and when it is left (Done, Back, another
// note). As on the desktop:
// - a save is only over the text it began from (expect: its MD5): one made elsewhere meanwhile (the window, Claude,
//   another device) isn't written over. The pane says so and offers Keep mine or Keep theirs; left without picking,
//   what was written goes into a new note, "Title (not saved)";
// - a note written in is named after its title once it is left (refile), if its file was named after the title it had;
// - what isn't saved yet is kept on the device (notedraft.js): a save that gets no answer is tried again, the page saves
//   as it goes out of sight, and a page that went before its save leaves the text for the next one;
// - New writes a note that isn't anywhere until it has words: its first save makes it, named after its heading.
import { ask, esc, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { readNote, refile, save as saveNote, titleOf, trash, when } from "./notedata.js";
import { draftOf, dropDraft, isKept, keepDraft, made, newKey, ours, sending, settleAll, waiting, wordless } from "./notedraft.js";
import { holds } from "./keepselection.js";
import { noteHtml } from "./notemd.js";
import { toggledBox } from "./notebox.js";

const SAVE_MS = 1200;       // the pause in typing that saves (NoteEditor.qml's own is about this)
const RETRY_MS = 5000;      // how often what got no answer is tried again

let pane = null, hooks = {};
let cur = null;             // { id, was, text, md5, modified, folder, editing, dirty, isNew, wrote, conflict, state,
                            //   key (its draft's), sent (the texts sent with no answer), failed (its last save got none) }
let chain = Promise.resolve();
let timer = 0;

// hooks: saved(note) the list should read again; gone() the note is no more (trashed); back() leaves it; tag(name)
export function initNotePage(el, h) {
  pane = el;
  hooks = h;
  pane.addEventListener("click", click);
  pane.addEventListener("input", e => {
    if (!cur || !e.target.matches(".ntext")) return;
    changed();
    state("");
    clearTimeout(timer);
    timer = setTimeout(save, SAVE_MS);
  });
}

const written = c => c.editing ? pane.querySelector(".ntext")?.value ?? c.text : c.text;
function changed() {
  cur.dirty = true;
  keepDraft(cur, written(cur));
}

// One after another: a save waits for the one before, and a rename for the save
function queue(fn) {
  const done = chain.then(fn);
  chain = done.catch(() => {});
  return done;
}

// The page is going out of sight, and may not come back (iOS ends it there; a reload): saved now, not after the pause
document.addEventListener("visibilitychange", () => document.visibilityState === "hidden" ? save(true) : again());
addEventListener("pagehide", () => save(true));
addEventListener("online", () => again());
setInterval(() => again(), RETRY_MS);

// What got no answer again: the open note's text, and the drafts an earlier page or a note left behind
let settling = false;
async function again() {
  if (document.visibilityState !== "visible") return;
  if (cur?.dirty && cur.failed && !cur.conflict) save();
  if (settling || !waiting(cur?.key)) return;
  settling = true;
  try {
    if (await queue(() => settleAll(cur?.key))) hooks.saved?.();
  } finally { settling = false; }
}
again();

// Before a reload the page itself asks for (newversion.js): the open note saved, if the computer answers soon
export const beforeReload = () => Promise.race([save(), new Promise(done => setTimeout(done, 3000))]);

export const current = () => cur;
// A new note's words not saved anywhere yet, for the page's own Reload (notes.js)
export function unsaved() {
  const words = written(cur);
  return wordless(words) ? {} : { key: cur.key, folder: cur.folder, words };
}
export const busy = () => !!cur && (cur.editing || cur.dirty || !!cur.conflict);

export async function openNote(id) {
  if (draftOf(id)) await queue(() => settleAll());
  const note = await readNote(id);
  cur = { id: note.id, was: note.title, text: note.text, md5: note.md5, modified: note.modified, folder: note.folder,
          editing: false, dirty: false, isNew: false, wrote: false, conflict: null, state: "",
          key: newKey(), sent: [], failed: false };
  const left = draftOf(id);       // still not saved: the note opens with it, and goes on trying
  if (left) {
    const [key, d] = left;
    Object.assign(cur, { key, text: d.text, md5: d.md5, was: d.was, sent: d.sent, dirty: true });
    save();
  }
  render();
  return cur;
}

// A note not yet anywhere, in folder, to write at once
export function newNote(folder) {
  cur = { id: "", was: "", text: "# ", md5: "", modified: "", folder: folder || "", editing: false, dirty: false,
          isNew: true, wrote: false, conflict: null, state: "", key: newKey(), sent: [], failed: false };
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

// Leaving the note (another one, Back, the view closed): its last text saved, a conflict left unpicked (or a note gone
// meanwhile) kept as a note of its own, the file named after its title. With no answer the text stays on the device and
// is sent later (again). Returns the note's id now ("" for none)
export async function leave() {
  clearTimeout(timer);
  const c = cur;
  if (!c) return "";
  c.text = written(c);
  await save();
  if (c.dirty && !(c.isNew && wordless(c.text))) {
    cur = null;                   // its draft is settled as any left behind
    await queue(() => settleAll());
    if (isKept(c)) toast("Not saved yet: kept on this device until it can be", true);
    return c.id;
  }
  await queue(() => renamed(c));
  if (cur === c) cur = null;
  return c.id;
}

async function renamed(c) {
  if (!c.wrote || c.isNew || !c.id) return;
  c.wrote = false;
  try {
    const n = await refile(c.id, c.was);
    c.id = n.id;
    c.was = n.title;
    if (c.dirty) keepDraft(c, written(c));      // typed meanwhile: its draft is the note's new name's
  } catch { /* keeps its name: nothing lost */ }
}

// last: the page is going (notedata.js). A save takes the text as it is when its turn comes
function save(last = false) {
  clearTimeout(timer);
  return queue(() => saveNow(last));
}

async function write(c, text, before, last) {
  const put = expect => saveNote({ id: c.id, text, expect }, last);
  const n = await put(c.md5).catch(e => {
    const mine = ours(e, text, before);       // an earlier save of ours, whose answer didn't come
    if (!mine) throw e;
    return put(mine);
  });
  Object.assign(c, { md5: n.md5, modified: n.modified, wrote: true });
}

async function saveNow(last) {
  const c = cur;
  if (!c || !c.dirty || c.conflict) return;
  const text = written(c);
  if (c.isNew && wordless(text)) return;      // nothing written yet: nothing made
  const before = c.sent;
  c.dirty = false;
  c.failed = false;
  c.sent = sending(before, text);
  keepDraft(c, text);
  state("Saving…");
  try {
    if (c.isNew) {
      // The save before this one got no answer, but may have made the note
      const there = await made(c.folder, before);
      const n = there || await saveNote({ folder: c.folder, text }, last);
      Object.assign(c, { isNew: false, id: n.id, was: n.title, md5: n.md5, modified: n.modified, folder: n.folder });
      if (there && there.text !== text) await write(c, text, before, last);
    } else {
      await write(c, text, before, last);
    }
    c.sent = [];
    if (c.dirty) keepDraft(c, written(c));    // typed or ticked meanwhile: c.text is newer than what was sent
    else {
      c.text = text;
      dropDraft(c);
    }
    state("Saved");
    hooks.saved?.(c);
    if (!c.editing) render();
    else renderHead();
  } catch (e) {
    c.dirty = true;
    c.failed = !e.status || e.status >= 500;      // a refusal would be the same again
    if (e.status < 500) c.sent = before;          // refused: that text wasn't saved
    keepDraft(c, written(c));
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

// Written in again, after the page's own Reload (notes.js). No keyboard comes up: only a tap brings iOS's
export const editOn = () => edit(true, false);

function edit(on, focus = true) {
  if (!cur) return;
  if (!on && cur.editing) {
    cur.text = pane.querySelector(".ntext").value;
    cur.editing = false;
    const c = cur;
    save();
    queue(() => renamed(c)).then(() => cur && !cur.editing && (render(), hooks.saved?.(cur)));
    render();
    return;
  }
  cur.editing = on;
  render();
  if (on && focus) {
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

let drawn = "";        // the text the page shows: older than cur's while its words are selected
export function render() {
  if (!pane) return;
  if (!cur) { pane.innerHTML = ""; return; }
  const c = cur;
  const keep = c.editing ? pane.querySelector(".ntext") : null;
  if (keep) return renderHead();
  if (holds(pane.querySelector(".nbody"), render)) return;      // its words selected: once they are let go
  pane.innerHTML = `<div class="nhead"></div><div class="nconf"></div>
    <div class="nbody${c.editing ? " editing" : ""}">${c.editing
      ? `<textarea class="ntext" spellcheck="true" autocapitalize="sentences" aria-label="The note's Markdown"></textarea>`
      : `<div class="md nmd">${noteHtml(c.text, c.folder) || '<p class="nempty">Nothing written yet.</p>'}</div>`}</div>
    <div class="nstate${c.state && !["Saved", "Saving…"].includes(c.state) ? " bad" : ""}">${esc(c.state)}</div>`;
  // As a value, not inside the tag: the parser would drop a first line break
  if (c.editing) pane.querySelector(".ntext").value = c.text;
  drawn = c.text;
  renderHead();
}

// MARK: Taps

async function click(e) {
  if (!cur) return;
  if (e.target.closest(".nback")) return hooks.back?.();
  if (e.target.closest(".nedit")) return edit(!cur.editing);
  const box = e.target.closest(".tp-box");
  if (box) {
    // read anew since it was drawn: its line may be another box's now, so the note as it is first
    if (drawn !== cur.text) return render();
    cur.text = toggledBox(cur.text, Number(box.dataset.box));
    changed();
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
      changed();
      renderHead();
      return save();
    }
    Object.assign(cur, { text: theirs.text, md5: theirs.md5, modified: theirs.modified, dirty: false, sent: [] });
    dropDraft(cur);
    const ta = pane.querySelector(".ntext");
    if (ta) ta.value = theirs.text;
    return render();
  }
  if (e.target.closest(".ntrash")) {
    const c = cur;
    if (!(await ask("Move to the trash?", `“${titleOf(c.text, c.id)}” goes to the computer's trash, where Files puts it back.`, "Move to the trash", true))) return;
    try {
      clearTimeout(timer);
      await queue(() => trash(c.id));
      c.dirty = false;
      dropDraft(c);
      toast("Moved to the trash");
      if (cur === c) cur = null;
      hooks.gone?.(c.id);
    } catch (err) {
      toast(err.message, true);
    }
  }
}

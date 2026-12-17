// A note's text not yet saved, kept on the device (drafts.js) from the first key until its save is answered (#4778). A
// page that went before that (a reload, iOS ending it in the background, no connection as the note was left) leaves it
// here, and the next one saves it: over the text it began from only, else into a note of its own, "Title (not saved)", as
// the window does.
// A draft: { id ("" for a note not made yet), folder, was, md5, text, sent }, sent the texts last sent with no answer:
// the computer may have saved one of them, so a note with it is ours, not another's change.
import { toast } from "./api.js";
import { all, drop, keep, kept } from "./drafts.js";
import { readNote, refile, save, data, load, titleOf } from "./notedata.js";

export const newKey = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
export const wordless = text => !text.replace(/^\s*#{0,6}\s*/, "").trim();

// c: the note open (notepage.js), text: what its field has
export function keepDraft(c, text) {
  if (c.isNew && wordless(text)) return drop("note", c.key);
  keep("note", c.key, { id: c.isNew ? "" : c.id, folder: c.folder, was: c.was, md5: c.md5, text, sent: c.sent });
}
// The texts sent with no answer and this one, the last few
export const sending = (sent, text) => [...sent.filter(x => x !== text), text].slice(-4);
export const isKept = c => !!kept("note", c.key);
export const dropDraft = c => drop("note", c.key);
export const draftOf = id => all("note").find(([, d]) => d.id === id);
export const waiting = but => all("note").some(([k]) => k !== but);

function retitled(text, title) {
  const lines = text.split("\n");
  const i = lines.findIndex(l => l.trim());
  if (i >= 0 && /^#{1,6}[ \t]+/.test(lines[i])) { lines[i] = lines[i].replace(/^(#{1,6})[ \t]+.*$/, `$1 ${title}`); return lines.join("\n"); }
  return `# ${title}\n\n${text}`;
}

// The note a save with no answer made, if it did: one in the folder with a text that was sent
export async function made(folder, sent) {
  if (!sent.length) return null;
  await load();
  if (data.error) throw new Error(data.error);
  const titles = sent.map(x => titleOf(x));      // "": no heading, so it is named Untitled, Untitled 2 …
  const like = n => titles.some(t => t ? n.title === t : n.title.startsWith("Untitled"));
  for (const n of data.notes.filter(n => n.folder === (folder || "") && like(n))) {
    const note = await readNote(n.id);
    if (sent.includes(note.text)) return note;
  }
  return null;
}

// What a save that was refused (e) began from now, when the note there is our own earlier save: its MD5. null: another's
export const ours = (e, text, sent) => e.status === 409 && e.note && (e.note.text === text || sent.includes(e.note.text)) ? e.note.md5 : null;

const gone = async id => { try { await readNote(id); return false; } catch (e) { return e.status === 404; } };

async function settle(key, d) {
  let { id, md5 } = d;
  if (!id) {
    const n = await made(d.folder, d.sent);
    if (!n) {
      keep("note", key, { ...d, sent: sending(d.sent, d.text) });
      return save({ folder: d.folder, text: d.text });
    }
    ({ id, md5 } = n);
  }
  const write = expect => save({ id, text: d.text, expect });
  try {
    await write(md5).catch(e => {
      const mine = ours(e, d.text, d.sent);
      if (!mine) throw e;
      return write(mine);
    });
  } catch (e) {
    if (e.status !== 409 && !([400, 404].includes(e.status) && await gone(id))) throw e;
    const text = retitled(d.text, `${titleOf(d.text, id)} (not saved)`);
    const copy = await made(d.folder, d.copied ? [text] : []);
    if (!copy) {
      keep("note", key, { ...d, copied: true });
      const n = await save({ folder: d.folder, text });
      toast(`Kept what you wrote as “${n.title}”`);
    }
    return;
  }
  // Its file named after its title, as on leaving a note written in; it keeps its name when that fails
  if (d.id) await refile(id, d.was).catch(() => {});
}

// Every draft but the open note's (but: its key) saved; true when there was one. One that can't be stays for the next time
export async function settleAll(but) {
  let any = false;
  for (const [key, d] of all("note")) {
    if (key === but) continue;
    try {
      await settle(key, d);
      drop("note", key);
      any = true;
    } catch { /* no answer: tried again (notepage.js) */ }
  }
  return any;
}

// Web kit: ClaudePasted (config/companion/kit/README.md)
// Pictures with a message to Claude (#4793), as the desktop's field takes a pasted one (Tasks' ClaudeThread, Ask
// Claude's toast): in a task's conversation (taskthread.js), a session's field and Ask Claude's (writebar.js). The
// row's Picture button (the device's photos, its camera, its files) and a picture pasted into the field (an iPad's
// keyboard, ⌘V) show as thumbnails above the words, each with its ×, made smaller as a new task's are (taskpics.js).
// Send sends each first (POST /api/pictures, lib/pictures.py), which keeps it on the computer where the desktop keeps
// one (a task's attachments, a project's pasted folder, Companion's own) and answers its path; the message then names
// each on a line of its own, "[Image: /…/IMG_1234.jpg]" (kit/ClaudePasted.js), and Claude reads it there. Ask Claude
// gets the paths beside its words instead (ask-claude --attach). A message that didn't go keeps its pictures, sent
// already, for Send again.
import { esc, toast } from "./api.js";
import { icon } from "./icons.js";
import { filesHTML, keepSent } from "./sentpics.js";
import { prepare } from "./taskpics.js";

const MOST = 10;                // pictures in one message (ask.py's ATTACH_MOST)

// The message sent: its words, then one line per picture (ClaudePasted.join)
export function withPictures(words, files) {
  return [words || "", ...files.map(f => `[Image: ${f.path}]`)].filter(l => l !== "").join("\n\n");
}

// A message of yours as the threads show it: its words, and its pictures small under them (sentpics.js). On their own
// lines as sent here and on the desktop, or inside the words where a terminal's session took them as one line
const MARK = /\[(Image|File): (\/[^\]\n]+)\]/g;
// say: how the words become HTML (threadline.js: with the tasks' numbers as links); pics: those of its pictures the
// computer has, [{ path, url, w, h }] (lib/namedpics.py)
export function messageHTML(text, say = esc, pics = []) {
  const files = [];
  const words = String(text || "").replace(MARK, (_, kind, path) => {
    files.push({ name: path.slice(path.lastIndexOf("/") + 1), image: kind === "Image", path, pic: pics.find(p => p.path === path) });
    return "";
  }).replace(/\n{3,}/g, "\n\n").trim();
  return say(words) + filesHTML(files, !words);
}

// The pictures of a message field: row is what holds the field (writerow.js's box, the Answer box's buttons' row): the
// thumbnails go first in it, a line of their own,
// button the Picture button in it, field the textarea a paste goes to; to() says where they go ("task:N",
// "session:ID", "ask"), changed() is called as they come and go (the row grows). Returns { count(), busy(),
// send() → [{name, path}] (sends the ones not sent yet; throws with why not), clear() }
export function messagePictures(row, button, field, { to, changed = () => {} }) {
  const pics = [];               // { name, data, url, w, h, path? (once sent) }
  let pending = 0;
  const strip = document.createElement("div");
  strip.className = "mp-pics tk-pics";
  row.prepend(strip);
  const input = document.createElement("input");
  Object.assign(input, { type: "file", accept: "image/*", multiple: true, hidden: true });
  row.append(input);

  // Their memory back, but not that of ones sent
  const free = list => { for (const p of list) if (!p.path) URL.revokeObjectURL(p.url); };
  const draw = () => {
    strip.innerHTML = pics.map((p, i) => `<span class="tk-pic"><img src="${esc(p.url)}" alt="${esc(p.name)}">
      <button type="button" data-drop="${i}" aria-label="Remove ${esc(p.name)}">${icon("x", 14)}</button></span>`).join("") +
      (pending ? `<span class="tk-pic wait">${icon("loader", 16)}</span>` : "");
    strip.hidden = !pics.length && !pending;
    changed();
  };
  const take = async files => {
    const list = [...files].filter(f => !f.type || f.type.startsWith("image/")).slice(0, Math.max(0, MOST - pics.length - pending));
    if (!list.length) return;
    pending += list.length;
    draw();
    for (const f of list) {
      try {
        const p = await prepare(f);
        if (p) pics.push(p);
      } catch (e) {
        toast(e.message || "The picture couldn't be read", true);
      }
      pending--;
      draw();
      strip.scrollLeft = strip.scrollWidth;     // where they are one row scrolling sideways: the one just added
    }
  };
  button.addEventListener("click", () => input.click());
  // Pressed, the button would take the focus and the keyboard would drop: the field keeps it (writebar.js's Send too)
  button.addEventListener("pointerdown", e => e.preventDefault());
  input.addEventListener("change", () => { take(input.files); input.value = ""; });
  strip.addEventListener("pointerdown", e => e.preventDefault());     // a picture taken out keeps the keyboard up too
  strip.addEventListener("click", e => {
    const b = e.target.closest("[data-drop]");
    if (!b) return;
    e.stopPropagation();
    free(pics.splice(+b.dataset.drop, 1));
    draw();
  });
  // A picture pasted into the field; text pasted stays the field's
  field.addEventListener("paste", e => {
    const files = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith("image/"));
    if (!files.length) return;
    e.preventDefault();
    take(files);
  });
  draw();

  return {
    count: () => pics.length,
    busy: () => pending > 0,
    async send() {
      const where = to();
      for (const p of pics) {
        if (p.path) continue;
        const r = await fetch("/api/pictures", { method: "POST", body: JSON.stringify({ to: where, name: p.name, data: p.data }),
          headers: { "Content-Type": "application/json", "X-Companion": "1" } });
        const got = await r.json().catch(() => ({}));
        if (!r.ok || !got.path) throw new Error(`${p.name}: ${got.error || `it didn't go (${r.status})`}`);
        p.path = got.path;
        p.name = got.name || p.name;
        keepSent(p.path, p);       // its message shows it at once (sentpics.js), whose the thumbnail's address is now
      }
      return pics.map(p => ({ name: p.name, path: p.path }));
    },
    // What is here, to put back after clear() (a thread come back to, taskthread.js): their addresses for the
    // thumbnails go with it, so new ones are made from the pictures themselves
    list: () => [...pics],
    put(list) {
      for (const p of list) pics.push({ ...p, url: `data:image/${/\.png$/i.test(p.name) ? "png" : "jpeg"};base64,${p.data}` });
      draw();
    },
    clear() {
      free(pics.splice(0));
      draw();
    },
  };
}

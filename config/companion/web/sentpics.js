// Web kit: AppFileRefs (config/companion/kit/README.md)
// The files sent with a message of yours, in its bubble (#6091): a picture small, a tap opens it over the whole screen
// (lightbox.js), several beside each other; any other file, and a picture that can't be had (the computer off, the file
// gone), a chip with its name. The computer gives each picture's address and size (lib/namedpics.py), so its place is
// there before it loads and the conversation doesn't jump. One sent from here just now shows from the device's own
// copy, from the moment it goes (msgpics.js), in the same place its line has later.
import { esc } from "./api.js";
import { icon } from "./icons.js";
import { openPictures } from "./lightbox.js";

const ONE = { w: 220, h: 180, min: 44 };        // px it fits in; one very long or very wide is cropped, not a line
const MANY = { w: 120, h: 100, min: 44 };       // two side by side in a phone's bubble
const RETRY_MS = 30000;                         // one that didn't load is a chip this long, then tried again
const OWN = 10;                                 // the device's copies kept: a message's most
const failed = new Map();                       // its address → when
const own = new Map();                          // path → { url (a blob's), w, h }, the oldest first

// The device's copy of a picture sent: its blob's address is this file's from here on. A path is used again once its
// file has gone (Ask Claude's is removed when its conversation has a copy, and a pasted one is always "Picture.png"):
// the newer picture is the one there
export function keepSent(path, { url, w, h }) {
  const was = own.get(path);
  if (was && was.url !== url) URL.revokeObjectURL(was.url);
  own.delete(path);           // to the newest place
  own.set(path, { url, w, h });
  while (own.size > OWN) {
    const [old, p] = own.entries().next().value;
    own.delete(old);
    URL.revokeObjectURL(p.url);
  }
}

// The size it is drawn in: whole within the box, never larger than it is, its sides at least min
export function fit(w, h, box) {
  if (!(w > 0 && h > 0)) return [Math.round(box.h * 4 / 3) > box.w ? box.w : Math.round(box.h * 4 / 3), box.h];
  const k = Math.min(1, box.w / w, box.h / h);
  return [Math.max(box.min, Math.round(w * k)), Math.max(box.min, Math.round(h * k))];
}

const chip = (name, image) => `<span class="mp-file">${icon(image ? "image" : "paperclip", 14)}<span>${esc(name)}</span></span>`;

// files: [{ name, image, path?, pic? }], pic the computer's { url, w, h }; alone: no words over them
export function filesHTML(files, alone = false) {
  if (!files?.length) return "";
  const shown = files.map(f => {
    const mine = f.image && own.get(f.path);
    if (mine) return { ...f, pic: { ...mine, big: mine.url } };
    const p = f.image && f.pic?.url && !(Date.now() - failed.get(f.pic.url) < RETRY_MS) ? f.pic : null;
    return { ...f, pic: p && { ...p, big: `${p.url}&big=1` } };
  });
  const pics = shown.filter(f => f.pic), rest = shown.filter(f => !f.pic);
  const box = pics.length > 1 ? MANY : ONE;
  return `<span class="mp-files${alone ? " alone" : ""}">${pics.map(f => {
    const [w, h] = fit(f.pic.w, f.pic.h, box);
    return `<button type="button" class="mp-pic" data-pic="${esc(f.pic.url)}" data-big="${esc(f.pic.big)}" data-name="${esc(f.name)}"` +
      ` aria-label="Open ${esc(f.name)}" style="width:${w}px;height:${h}px"><img src="${esc(f.pic.url)}" alt=""></button>`;
  }).join("")}${rest.map(f => chip(f.name, f.image)).join("")}</span>`;
}

document.addEventListener("click", e => {
  const b = e.target.closest?.(".mp-pic");
  if (!b) return;
  const all = [...b.parentElement.querySelectorAll(".mp-pic")];
  openPictures(all.map(x => ({ url: x.dataset.big, name: x.dataset.name })), all.indexOf(b));
});
// An img's error doesn't bubble: caught on its way down
document.addEventListener("error", e => {
  const b = e.target.closest?.(".mp-pic");
  if (!b) return;
  failed.set(b.dataset.pic, Date.now());
  b.outerHTML = chip(b.dataset.name, true);
}, true);

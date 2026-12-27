// Pictures for a new task (#4416): the New task sheet's Picture button (the device's photos, its camera, its files)
// and a picture pasted into the sheet (an iPad's keyboard, ⌘V) show as thumbnails under it, each with its ×, and are
// attached once the task is added (POST /api/tasks/attach, taskdata.js), into its attachments as the desktop's are.
// A photo is scaled down here before it is sent: an iPhone's is 12–48 MP and HEIC, which Tasks' window doesn't show
// and the Hub would carry to every computer, every version kept; a screenshot small enough goes as it is, sharp.
import { esc, toast } from "./api.js";
import { icon } from "./icons.js";

const KEEP_TYPES = { "image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp" };
const KEEP_BYTES = 4 * 1024 * 1024;     // a picture of a kept type and this size or less goes as it is
const KEEP_EDGE = 4096;                 // …unless its longer side is past this (a phone's screenshot is ~2900)
const EDGE = 2560;                      // a scaled one's longer side: a screen's worth, still readable when zoomed;
                                        // a JPEG (a photo) past it is scaled even when small enough
const QUALITY = 0.85;
const MOST = 10;                        // pictures in one task: as many as the Hub's rule would want at once

// The file's picture, decoded by the web view (HEIC too, on iOS); null when it can't be
function decode(file) {
  return new Promise(resolve => {
    const url = URL.createObjectURL(file), img = new Image();
    img.onload = () => resolve({ img, url });
    img.onerror = () => { URL.revokeObjectURL(url); resolve(null); };
    img.src = url;
  });
}

const base64 = blob => new Promise((resolve, reject) => {
  const r = new FileReader();
  r.onload = () => resolve(String(r.result).replace(/^data:[^,]*,/, ""));
  r.onerror = () => reject(r.error);
  r.readAsDataURL(blob);
});

// A name Tasks keeps, with the suffix of what is sent: "IMG_1234.HEIC" scaled is "IMG_1234.jpg", a pasted one "Picture.png"
function nameFor(file, ext) {
  // no "[" or "]": a message names a picture as "[Image: path]" (msgpics.js, #4793)
  const stem = (file.name || "").replace(/\.[^.]*$/, "").replace(/[\/\\]/g, "").replace(/\[/g, "(").replace(/\]/g, ")")
    .replace(/^\.+/, "").trim();
  return (stem && stem !== "image" ? stem : "Picture") + ext;
}

// { name, data (base64), url (its thumbnail's), w, h } for one file, or null with a toast when it isn't a picture
export async function prepare(file) {
  const got = await decode(file);
  if (!got) { toast(`${file.name || "That"} isn't a picture this device can open`, true); return null; }
  const { img, url } = got;
  const w = img.naturalWidth, h = img.naturalHeight, ext = KEEP_TYPES[file.type];
  if (ext && file.size <= KEEP_BYTES && Math.max(w, h) <= (file.type === "image/jpeg" ? EDGE : KEEP_EDGE)) {
    return { name: nameFor(file, ext), data: await base64(file), url, w, h };
  }
  const k = Math.min(1, EDGE / Math.max(w, h));
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * k));
  c.height = Math.max(1, Math.round(h * k));
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  const blob = await new Promise(r => c.toBlob(r, "image/jpeg", QUALITY));
  if (!blob) { URL.revokeObjectURL(url); toast("The picture couldn't be made smaller", true); return null; }
  return { name: nameFor(file, ".jpg"), data: await base64(blob), url, w, h };
}

// The sheet's picture row in `el`, its paste in `sheetEl`; `button` opens the device's pictures (New task's chip,
// tasknew.js), else a Picture button of its own under the row. Returns { list() → the pictures ready, busy() → still
// preparing some, free() → their thumbnails' memory back }
export function picturePicker(el, sheetEl, button = null) {
  const pics = [];
  let pending = 0;
  el.innerHTML = `<div class="tk-pics"></div>
    ${button ? "" : `<button type="button" class="tk-pic-add">${icon("image-plus", 16)}<span>Picture</span></button>`}
    <input type="file" accept="image/*" multiple hidden>`;
  const row = el.querySelector(".tk-pics"), input = el.querySelector("input");
  const draw = () => {
    row.innerHTML = pics.map((p, i) => `<span class="tk-pic"><img src="${esc(p.url)}" alt="${esc(p.name)}">
      <button type="button" data-drop="${i}" aria-label="Remove ${esc(p.name)}">${icon("x", 14)}</button></span>`).join("") +
      (pending ? `<span class="tk-pic wait">${icon("loader", 16)}</span>` : "");
    row.hidden = !pics.length && !pending;
  };
  const take = async files => {
    const list = [...files].filter(f => !f.type || f.type.startsWith("image/")).slice(0, MOST - pics.length - pending);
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
    }
  };
  (button || el.querySelector(".tk-pic-add")).onclick = () => input.click();
  input.addEventListener("change", () => { take(input.files); input.value = ""; });
  row.addEventListener("click", e => {
    const b = e.target.closest("[data-drop]");
    if (!b) return;
    const [p] = pics.splice(+b.dataset.drop, 1);
    URL.revokeObjectURL(p.url);
    draw();
  });
  // A picture pasted anywhere in the sheet (text pasted in the title stays the title's)
  sheetEl.addEventListener("paste", e => {
    const files = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith("image/"));
    if (!files.length) return;
    e.preventDefault();
    take(files);
  });
  draw();
  return {
    list: () => pics.slice(),
    busy: () => pending > 0,
    free: () => { for (const p of pics) URL.revokeObjectURL(p.url); },
  };
}

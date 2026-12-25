// Web kit: AppFileRefs (config/companion/kit/README.md)
// The pictures a message of Claude's names by their paths, as thumbnails under it (#6024), as on the desktop: in a
// session's, a task's, a project manager's and Ask Claude's conversation (threadline.js, ask.js) and under a question
// (question.js). A tap opens one over the whole screen, a swipe goes to the message's others (lightbox.js).
// The computer finds them and gives each an address by an ID, never a path (lib/namedpics.py). One that doesn't load
// (cleaned from /tmp since, the computer off) goes away: its path is in the words.
import { esc } from "./api.js";
import { openPictures } from "./lightbox.js";

const RETRY_MS = 30000;          // one that didn't load is left out of what is drawn this long, then tried again
const failed = new Map();        // its address → when

// pics: [{ name, url }]
export function namedHTML(pics) {
  const now = Date.now();
  const list = (pics || []).filter(p => !(now - failed.get(p.url) < RETRY_MS));
  if (!list.length) return "";
  return `<div class="named-pics">${list.map(p => `<button type="button" class="named-pic" data-named="${esc(p.url)}" aria-label="Open ${esc(p.name)}">` +
    `<img src="${esc(p.url)}" alt=""><span>${esc(p.name)}</span></button>`).join("")}</div>`;
}

document.addEventListener("click", e => {
  const b = e.target.closest?.(".named-pic");
  if (!b) return;
  const all = [...b.parentElement.querySelectorAll(".named-pic")];
  openPictures(all.map(x => ({ url: `${x.dataset.named}&big=1`, name: x.querySelector("span").textContent })), all.indexOf(b));
});
// An img's error doesn't bubble: caught on its way down
document.addEventListener("error", e => {
  const b = e.target.closest?.(".named-pic");
  if (!b) return;
  failed.set(b.dataset.named, Date.now());
  const box = b.parentElement;
  b.remove();
  if (!box.children.length) box.remove();
}, true);

// Web kit: AppSearchField (config/companion/kit/README.md)
// A search field floating at a list's foot (#4995), as iOS's own apps have it now: a capsule about 80 % of the list's
// width in its middle, over the rows as they scroll under it, in the thumb's reach on a phone and an iPad alike. One
// part for every view with a search (Inbox, Notes, Deck's Search), so they look and work the same; each keeps its own
// search (what find does with the words), only the place is this file's (floatsearch.css).
// The magnifier at its left and Enter search at once (and put the keyboard away); a view that searches as you type
// gives a delay. The × at its right, shown while there are words, empties the field; Escape does too, kept from the
// view's own Escape (which would close it). While the keyboard is up the view is the part that shows (keyboard.js),
// so the field sits on the keyboard.
import { esc } from "./api.js";
import { glyph } from "./glyph.js";

// The field's HTML: a form, so iOS's keyboard has its Search key. cls: the input's own class (the view finds it by it)
export function searchHtml({ placeholder, label, value = "", cls = "" }) {
  return `<form class="af-find" role="search" action="#">
    <button type="submit" class="fs-go" aria-label="Search">${glyph("search")}</button>
    <input type="search" class="${esc(cls)}" enterkeyhint="search" placeholder="${esc(placeholder)}" aria-label="${esc(label)}"
      autocomplete="off" value="${esc(value)}">
    <button type="button" class="fs-clear" aria-label="Clear the search">${glyph("x")}</button></form>`;
}

// The field's keys and buttons, on root (the view): its field may be drawn again later (Deck's, per page), so they are
// listened for there. find(words): the view's search; delay (ms): as you type too, after this long without a key
export function wireSearch(root, { find, delay = 0 }) {
  let timer = 0;
  const now = input => { clearTimeout(timer); find(input.value); };
  const field = e => e.target.closest?.(".af-find")?.querySelector("input");
  root.addEventListener("input", e => {
    if (!delay || !e.target.matches(".af-find input")) return;
    clearTimeout(timer);
    const input = e.target;
    // not once the view has closed: another opened meanwhile would be searched for words its field doesn't show
    timer = setTimeout(() => input.isConnected && find(input.value), delay);
  });
  root.addEventListener("submit", e => {
    const input = field(e);
    if (!input) return;
    e.preventDefault();
    now(input);
    input.blur();
  });
  root.addEventListener("click", e => {
    if (!e.target.closest(".fs-clear")) return;
    const input = field(e);
    input.value = "";
    input.focus();
    now(input);
  });
  root.addEventListener("keydown", e => {
    if (e.key !== "Escape" || !e.target.matches(".af-find input") || !e.target.value) return;
    e.stopPropagation();
    e.target.value = "";
    now(e.target);
  });
}

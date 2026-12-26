// A selection kept while what it is in would be drawn anew (#6031): a running session's thread is written again every few
// seconds, which took away the words just selected, before Copy was reached. So a part with something selected in it
// waits, and is drawn once the selection is let go, as it is by then. What a view draws goes through rewrite()
// (keepplace.js), which asks here; one that writes its innerHTML itself asks holds() first.

const SETTLE_MS = 250;        // after it is let go: the press that did it is over first, or its click would be lost
const waiting = new Map();    // the element → what draws it, the latest only
let timer = 0;

// Whether something in el is selected
export function selecting(el) {
  const s = typeof getSelection === "function" ? getSelection() : null;
  return !!s && !s.isCollapsed && s.rangeCount > 0 && s.getRangeAt(0).intersectsNode(el) && !!String(s);
}

// true: el waits, and draw() runs once nothing in it is selected. false: draw it now; what waited is out of date
export function holds(el, draw) {
  if (el && selecting(el)) { waiting.set(el, draw); return true; }
  waiting.delete(el);
  return false;
}

function settle() {
  for (const [el, draw] of [...waiting]) {
    if (el.isConnected && selecting(el)) continue;
    waiting.delete(el);
    if (el.isConnected) draw();
  }
}

// The selection gone: another page opens, a button was pressed
export function letGo() {
  const s = typeof getSelection === "function" ? getSelection() : null;
  if (s && !s.isCollapsed) s.removeAllRanges();
}

if (typeof document !== "undefined") {
  document.addEventListener("selectionchange", () => {
    if (!waiting.size) return;
    clearTimeout(timer);
    timer = setTimeout(settle, SETTLE_MS);
  });
  // iOS keeps a selection through a tap on what can't be selected: a button's own redraw would wait on it for good.
  // Capture: before the button does its work
  document.addEventListener("click", e => {
    if (!(e.target instanceof Element)) return;
    const s = getComputedStyle(e.target);
    if ((s.userSelect || s.webkitUserSelect) === "none") letGo();
  }, true);
  addEventListener("popstate", letGo, true);
}

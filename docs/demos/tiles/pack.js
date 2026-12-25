// Where the tiles go: each in turn to the first place it fits, reading from the top left, so a small one fills a hole a
// wide one left. Only the order and the sizes are kept, as in Companion (#5945); the places always follow from them.
"use strict";
// list: [{ id, w, h }] in order. pinned: { id, x, y }, the tile being resized, whose place is taken before the others'.
// Returns { at: { id: { x, y, w, h } }, rows }
function pack(list, cols, pinned) {
  const taken = new Set(), at = {};
  const free = (x, y, w, h) => {
    for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) if (taken.has(j * cols + i)) return false;
    return true;
  };
  const put = (t, x, y) => {
    for (let j = y; j < y + t.h; j++) for (let i = x; i < x + t.w; i++) taken.add(j * cols + i);
    at[t.id] = { x, y, w: t.w, h: t.h };
  };
  if (pinned) put(list.find(t => t.id === pinned.id), pinned.x, pinned.y);
  for (const t of list) {
    if (at[t.id]) continue;
    for (let n = 0; ; n++) {
      const x = n % cols, y = Math.floor(n / cols);
      if (x + t.w <= cols && free(x, y, t.w, t.h)) { put(t, x, y); break; }
    }
  }
  return { at, rows: Math.max(0, ...Object.values(at).map(p => p.y + p.h)) };
}
// The order that places give: read from the top left
const reading = at => Object.keys(at).sort((a, b) => at[a].y - at[b].y || at[a].x - at[b].x);

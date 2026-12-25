// The home's tiles in sizes (#5960): the five there are and a sixth for Tasks and Today, and where tiles of those sizes go. Each goes in turn to the
// first place it fits, reading from the top left, so a small one fills a hole a wide one left. Only the order and the
// sizes are kept (homeorder.js): the places always follow from them. Pure, so homepack_test.py runs it in node.

// By their place in this list everywhere else (a tile's data-at); the names are what is kept
export const SIZES = [["1x1", 1, 1], ["2x1", 2, 1], ["4x1", 4, 1], ["4x2", 4, 2], ["4x3", 4, 3], ["4x6", 4, 6]]
  .map(([name, w, h]) => ({ name, w, h }));

// list: [{ id, w, h }] in order. pinned: { id, x, y }, the tile being resized, whose place is taken before the others'.
// Returns { at: { id: { x, y, w, h } }, rows }
export function pack(list, cols, pinned) {
  const taken = new Set(), at = {};
  const free = (x, y, w, h) => {
    for (let j = y; j < y + h; j++) for (let i = x; i < x + w; i++) if (taken.has(j * cols + i)) return false;
    return true;
  };
  const put = (t, x, y) => {
    for (let j = y; j < y + t.h; j++) for (let i = x; i < x + t.w; i++) taken.add(j * cols + i);
    at[t.id] = { x, y, w: t.w, h: t.h };
  };
  const first = pinned && list.find(t => t.id === pinned.id);
  if (first) put(first, pinned.x, pinned.y);
  for (const t of list) {
    for (let n = 0; !at[t.id]; n++) {
      const x = n % cols, y = Math.floor(n / cols);
      if (x + t.w <= cols && free(x, y, t.w, t.h)) put(t, x, y);
    }
  }
  return { at, rows: Math.max(0, ...Object.values(at).map(p => p.y + p.h)) };
}

// The order that places give: read from the top left
export const reading = at => Object.keys(at).sort((a, b) => at[a].y - at[b].y || at[a].x - at[b].x);

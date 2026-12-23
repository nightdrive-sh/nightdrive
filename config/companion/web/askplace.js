// Where Ask Claude's floating button stands (#5789, askfab.js), and what a pull on its drawer comes to (sheetdrag.js).
// Pure, for their test (askfab_test.py).

// The button's top edge: at its place in the corner, or above what stands there (a thread's write row, a view's buttons,
// a list's floating search, Deck's player), each of which it clears by gap. bars: their rects ({ left, right, top,
// bottom }); spot: the button's own place ({ left, right, top, bottom }); null when that would take it above `least`
// (a question's card up half the view): there is no room for it
export function clear(bars, spot, gap, least = 0) {
  const size = spot.bottom - spot.top;
  let top = spot.top;
  // from the lowest up: one it moved above may bring it onto the next
  for (const b of [...bars].sort((x, y) => y.bottom - x.bottom)) {
    if (b.right <= b.left || b.bottom <= b.top || b.right <= spot.left || b.left >= spot.right) continue;
    if (b.top < top + size + gap && b.bottom > top - gap) top = b.top - gap - size;
  }
  return top < least ? null : top;
}

const FLICK = 0.5;          // px/ms down at let go: closed however far it came
const FLICK_MIN_PX = 40;    // ... once it has come this far
const AWAY = 1 / 3;         // of its height: let go past it, it closes

// Whether a drawer let go at y px below its place, moving v px/ms down, closes
export const goes = (y, v, height) => y > height * AWAY || (v > FLICK && y > FLICK_MIN_PX);

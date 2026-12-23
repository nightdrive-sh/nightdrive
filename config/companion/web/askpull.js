// What a pull on Ask Claude's drawer comes to (sheetdrag.js, #5789). Pure, for its test (askfab_test.py).

const FLICK = 0.5;          // px/ms down at let go: closed however far it came
const FLICK_MIN_PX = 40;    // ... once it has come this far
const AWAY = 1 / 3;         // of its height: let go past it, it closes

// Whether a drawer let go at y px below its place, moving v px/ms down, closes
export const goes = (y, v, height) => y > height * AWAY || (v > FLICK && y > FLICK_MIN_PX);

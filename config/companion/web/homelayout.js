// Where the home's tiles stand (home.js). Until a tile has been given a size on this kind of device, as the home always
// was: the low tiles two or three in a row, a phone's Now playing across (home.css). Once one has (#5960), in cells: a
// phone has four across, an iPad eight or twelve, so its widest tile, four too, is half the home or less, and the low
// tiles are packed in them by their sizes (homepack.js, hometiles.css). Tasks and Today keep their row over them until one
// of the two has a size itself: then both are among the others, small ones drawn as they are.
import { SIZES, pack } from "./homepack.js";
import { PHONE } from "./viewslide.js";

const CELL = 80;                  // px a cell is about; their number across goes by fours, a wide tile's width
// px a row is: a low tile's height without sizes too (home.css), so the first size given changes no other tile's height.
// A cell's own width made a large phone's rows a third higher
const row = () => PHONE.matches ? 66 : 88;

// The largest size a tile has something to show at, and the one it has with none given: Now playing, with its buttons,
// a phone's whole width as it was
const most = t => t.size === "tall" ? 5 : t.face ? 4 : 1;
const usual = t => t.id === "deck" ? 2 : t.size === "tall" ? 3 : 1;
export const sizeOf = (t, sizes) => {
  const i = SIZES.findIndex(s => s.name === sizes[t.id]);
  return Math.min(most(t), i < 0 ? usual(t) : i);
};
// Tasks and Today where they stand over the others, in no cells
export function over(list, sizes) {
  const tall = list.filter(t => t.size === "tall");
  return tall.some(t => sizes[t.id]) ? [] : tall;
}
export const allowed = t => SIZES.slice(0, most(t) + 1);

// Each low card's span in the six columns where the home is wide (home.css): two in a row up to six cards, past that
// three in a row, the rows as even as they go and the shorter ones first, so Now playing (the first, with its
// buttons) keeps a half row: seven are 2 + 2 + 3, eight 2 + 3 + 3
function lowSpans(n) {
  if (n <= 6) return Array(n).fill(3);
  const rows = Math.ceil(n / 3), out = [];
  for (let r = 0; r < rows; r++) {
    const k = Math.floor(n / rows) + (r >= rows - n % rows ? 1 : 0);
    for (let i = 0; i < k; i++) out.push(6 / k);
  }
  return out;
}

// The cells of the home as wide as it is now; a home under an app's view has no width, and keeps the last ones
let last = { cols: 4, gap: 12, cell: CELL, row: 66 };
export function cells(box) {
  const s = getComputedStyle(box), w = box.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
  if (!(w > 0)) return last;
  const gap = parseFloat(s.columnGap) || 12;
  const cols = Math.max(4, 4 * Math.round((w + gap) / (CELL + gap) / 4)), cell = (w - gap * (cols - 1)) / cols;
  return last = { cols, gap, cell, row: row() };
}

// Each tile's place for that order. sizes: { id: "4x2" }, pinned: the one being resized (homepack.js). Its other classes
// are its own (render). Returns the places in cells, none while no tile has a size
export function place(box, list, sizes, pinned) {
  const tall = over(list, sizes), low = list.filter(t => !tall.includes(t));
  const sized = low.length > 0 && Object.keys(sizes).length > 0;
  // a lone tall tile takes the row; on a phone a lone last low card does (home.css .odd), Now playing always
  const rest = low.filter(t => t.id !== "deck");
  box.classList.toggle("has-tall", tall.length > 0);
  box.classList.toggle("sized", sized);
  const spans = lowSpans(low.length), g = sized && cells(box);
  const talls = PHONE.matches ? tall.length : Math.ceil(tall.length / 2);
  const got = sized && pack(low.map(t => ({ id: t.id, ...SIZES[sizeOf(t, sizes)] })), g.cols, pinned);
  if (sized) for (const [k, v] of [["cols", g.cols], ["cell", `${g.cell}px`], ["row", `${g.row}px`], ["gap", `${g.gap}px`], ["talls", talls]]) box.style.setProperty(`--${k}`, v);
  for (const t of list) {
    const el = box.querySelector(`[data-tile="${t.id}"]`);
    el.classList.toggle("lone", tall.length % 2 === 1 && t === tall.at(-1));
    el.classList.toggle("odd", !sized && rest.length % 2 === 1 && t === rest.at(-1));
    // Tasks and Today have both looks in them: their rows whole at the largest size, else as the low ones
    const at = sized && !tall.includes(t) ? sizeOf(t, sizes) : null, high = t.size === "tall" && (at === null || at > 4);
    el.classList.toggle("tall", high);
    el.classList.toggle("low", !high);
    if (tall.includes(t)) {
      el.style.gridArea = "";
      delete el.dataset.at;
      continue;
    }
    el.style.setProperty("--wide", spans[low.indexOf(t)]);
    if (sized) {
      const p = got.at[t.id];
      el.style.gridArea = `${talls + p.y + 1} / ${p.x + 1} / span ${p.h} / span ${p.w}`;
      el.dataset.at = at;
    } else {
      el.style.gridArea = "";
      delete el.dataset.at;
    }
  }
  return got && got.at;
}

// While a tile is up or resized the tall row keeps its height: on an iPad it fills what the low rows leave, so one more
// row would move all of them under the finger. Returns what lets it go again
export function holdTall(box) {
  if (box.classList.contains("has-tall")) box.style.setProperty("--tall", getComputedStyle(box).gridTemplateRows.split(" ")[0]);
  return () => box.style.removeProperty("--tall");
}

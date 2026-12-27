// A list's rows moved by their grips: Up Next's (podcasts.js, #5741), a route's places (mapswayview.js, #6114). The row follows the finger, the others make room, and let go
// it is where it was dropped. done(id, place): place 1 is the first. settled(): nothing moved, and the
// list, left alone meanwhile, is to be drawn as it is now.
const EDGE = 60, STEP = 9;      // px from the list's end where it scrolls by itself, and how far at a time

// of: the list that scrolls, its rows, their grips, and the name of a row's id among its data-
export function moveRows(root, done, settled, of = { list: ".pd-list", row: ".pd-row", grip: ".pd-grip", id: "ep" }) {
  let m = null;                 // { row, rows, from, to, y, h, list, top, timer }
  const rowsOf = list => [...list.querySelectorAll(of.row)];

  function follow(y) {
    m.y = y;
    const dy = y - m.start + (m.list.scrollTop - m.top);
    m.row.style.transform = `translateY(${dy}px)`;
    const at = m.from + Math.round(dy / m.h);
    m.to = Math.max(0, Math.min(m.rows.length - 1, at));
    m.rows.forEach((r, i) => {
      if (r === m.row) return;
      const by = i > m.from && i <= m.to ? -m.h : i < m.from && i >= m.to ? m.h : 0;
      r.style.transform = by ? `translateY(${by}px)` : "";
    });
  }
  function scroll() {
    const box = m.list.getBoundingClientRect();
    const by = m.y < box.top + EDGE ? -STEP : m.y > box.bottom - EDGE ? STEP : 0;
    if (by) { m.list.scrollTop += by; follow(m.y); }
    m.timer = requestAnimationFrame(scroll);
  }
  function end(keep) {
    if (!m) return;
    cancelAnimationFrame(m.timer);
    const { row, rows, from, to, list } = m;
    m = null;
    list.classList.remove("moving");
    row.classList.remove("held");
    for (const r of rows) r.style.transform = "";
    if (!keep || to === from || !row.isConnected) return settled();
    // In its new place at once; the answer's list then finds it there (podcastrows.js patch)
    if (to > from) rows[to].after(row); else rows[to].before(row);
    done(row.dataset[of.id], to + 1);
  }
  root.addEventListener("pointerdown", e => {
    const grip = e.target.closest(of.grip);
    if (!grip || m) return;
    e.preventDefault();
    const row = grip.closest(of.row), list = row.closest(of.list), rows = rowsOf(list), from = rows.indexOf(row);
    const next = rows[from + 1] || rows[from - 1];
    m = { row, rows, from, to: from, start: e.clientY, y: e.clientY, list, top: list.scrollTop,
          h: next ? Math.abs(next.offsetTop - row.offsetTop) : row.offsetHeight, timer: 0 };
    grip.setPointerCapture(e.pointerId);
    list.classList.add("moving");
    row.classList.add("held");
    m.timer = requestAnimationFrame(scroll);
  });
  root.addEventListener("pointermove", e => { if (m) follow(e.clientY); });
  root.addEventListener("pointerup", () => end(true));
  root.addEventListener("pointercancel", () => end(false));
}

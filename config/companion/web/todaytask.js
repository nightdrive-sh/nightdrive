// What a task's row in the Today view does (#6026), through the Tasks view's own changes (taskdata.js edit, taskask.js), each
// with Undo: ✓ marks it done, its other button moves it: the desktop's w (tomorrow, next Monday, in a week, no due), and
// today for one that isn't due today; a suggestion's puts it on today.
import { esc, sheet, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { icon } from "./icons.js";
import { askDone } from "./taskask.js";
import { addDays, data, edit, inside, isoDay } from "./taskdata.js";
import { days } from "./todayparts.js";

const named = t => t.number ? `#${t.number}` : `“${t.title}”`;
// The page's own copy of it, which knows its steps and the tasks inside; one it hasn't is as its row says
const whole = row => data.tasks.find(t => t.uid === row.id) || { ...row, uid: row.id };
export const suggested = n => data.tasks.find(t => Number(t.number) === Number(n));

async function change(uid, what) {
  try {
    await edit(uid, what);
    return true;
  } catch (e) {
    toast(e.message || "It didn't work", true);
    return false;
  }
}

export async function done(row) {
  const t = whole(row), how = await askDone(t);
  if (!how) return;
  // Its open tasks inside went with it, so Undo brings them back too
  const kids = [], under = uid => { for (const k of inside(uid)) if (!k.done && !kids.includes(k.uid)) { kids.push(k.uid); under(k.uid); } };
  under(t.uid);
  if (!await change(t.uid, how)) return;
  toast(`${named(t)} is done`, false, { label: "Undo", run: async () => {
    if (await change(t.uid, { done: false })) for (const uid of kids) await change(uid, { done: false });
  } });
}

async function move(row, { day, said }) {
  const t = whole(row), was = t.due || null;
  if (await change(t.uid, { due: day || null }))
    toast(`${named(t)} ${said}`, false, { label: "Undo", run: () => change(t.uid, { due: was }) });
}

const today = () => isoDay(new Date());
export const toToday = row => move(row, { day: today(), said: "on today" });

// The days to pick from, each with its date
export function pickDay(row) {
  const t = whole(row), list = days(t.due, today(), addDays);
  const s = sheet(`<div class="row"><span class="td-s-title">${esc(t.title)}</span>
      <button class="close" aria-label="Close">${icon("x", 18)}</button></div>
    <div class="tv-days">${list.map((d, i) => `<button class="af-row" data-day="${i}">${glyph(d.day ? (d.name === "Today" ? "sun" : "calendar") : "calendar-x")}
      <span>${d.name}</span><b>${d.day && !/^To/.test(d.name) ? esc(date(d.day)) : ""}</b></button>`).join("")}</div>`, { cls: "small tv-move-sheet" });
  s.el.querySelector(".close").onclick = s.close;
  s.el.querySelector(".tv-days").onclick = e => {
    const b = e.target.closest("[data-day]");
    if (!b) return;
    s.close();
    move(row, list[b.dataset.day]);
  };
}
const date = day => { const [y, m, d] = day.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }); };

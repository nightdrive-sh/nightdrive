// A made-up photo library for the demo: about 5000 photos over eleven years, always the same ones (seeded). Each is only
// numbers (when, which scene, its shape, a folder); scenes.js draws the picture from them. Nothing here is anyone's.
"use strict";
const Lib = (() => {
  const TODAY = new Date(2026, 11, 22, 21, 0);      // the demo's own "now", so its pictures stay the same
  const DAY = 864e5;
  const rng = seed => () => { seed |= 0; seed = seed + 0x6d2b79f5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
                              t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const r = rng(5720), pick = a => a[Math.floor(r() * a.length)], int = (a, b) => a + Math.floor(r() * (b - a + 1));

  // The scenes a month tends to have (scenes.js's names)
  const SEASON = [
    ["snow", "aurora", "city", "coffee"], ["snow", "aurora", "mountains", "city"], ["snow", "mountains", "coffee", "lake"],
    ["forest", "lake", "city", "coffee"], ["flowers", "forest", "lake", "balloons"], ["flowers", "sea", "lake", "forest"],
    ["sea", "lake", "flowers", "balloons", "mountains"], ["sea", "lake", "mountains", "balloons", "flowers"],
    ["forest", "lake", "mountains", "coffee"], ["forest", "mountains", "city", "coffee"], ["city", "coffee", "forest", "aurora"],
    ["snow", "city", "snow", "aurora"]];
  const CAMERAS = [["Pocket 4", "f/1.8"], ["Pocket 6", "f/1.6"], ["Pocket 9", "f/1.7"], ["Mirrorless M2 · 35 mm", "f/4.0"]];
  const SHAPES = [4 / 3, 4 / 3, 4 / 3, 3 / 4, 3 / 4, 3 / 2, 3 / 2, 2 / 3, 1, 2.3];

  const photos = [];
  let n = 1200;
  function add(day, count, kind, folder) {
    const camera = CAMERAS[day.getFullYear() < 2019 ? int(0, 1) * 3 : day.getFullYear() < 2023 ? pick([1, 1, 3]) : pick([2, 2, 3])];
    // A day's photos come in a few bursts: the same scene and light, a little apart
    let left = count;
    while (left > 0) {
      const burst = Math.min(left, int(1, 4)), scene = folder === "Recipes" || r() < .6 ? kind : pick(SEASON[day.getMonth()]), look = int(1, 1e9);
      let t = day.getTime() + (scene === "aurora" ? int(21 * 60, 23 * 60 + 40) : int(7 * 60, 22 * 60)) * 6e4;
      for (let i = 0; i < burst; i++, t += int(5, 400) * 1e3) {
        if (t > TODAY) continue;
        const ar = scene === "wall" || scene === "shot" ? 16 / 10 : pick(SHAPES), mp = camera[1] === "f/4.0" ? 24 : 12;
        const w = Math.round(Math.sqrt(mp * 1e6 * ar)), d = new Date(t);
        const p2 = v => String(v).padStart(2, "0");
        photos.push({
          id: ++n, t, scene, look, seed: int(1, 1e9), ar, w, h: Math.round(w / ar), folder: folder || "", camera: camera[0],
          lens: `${camera[1]} · 1/${pick([60, 125, 250, 500, 1000])} s · ISO ${pick([50, 100, 200, 400, 1600])}`,
          mb: Math.round((mp / 5 + r() * mp / 4) * 10) / 10,
          name: scene === "shot" ? `Screenshot ${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}.${p2(d.getMinutes())}.${p2(d.getSeconds())}.png`
              : scene === "wall" ? `wall-${n}.jpg` : `IMG_${n}.jpg`,
        });
      }
      left -= burst;
    }
  }
  const at = (y, m, d) => new Date(y, m, d);
  for (let y = 2016; y <= 2026; y++) for (let m = 0; m < 12; m++) {
    const days = new Set(), many = m > 4 && m < 8 ? 9 : 5;
    for (let i = int(2, many); i > 0; i--) days.add(int(1, 28));
    for (const d of days) add(at(y, m, d), r() < .3 ? int(8, 26) : int(1, 6), pick(SEASON[m]), m > 3 && m < 9 && r() < .12 ? "Garden" : "");
  }
  // The trips: a folder each, many photos a day
  for (let y = 2018; y <= 2026; y++) for (let d = 0; d < 6; d++) add(at(y, 6, 8 + d + y % 5), int(6, 26), pick(["lake", "lake", "sea", "forest"]), "Cottage");
  [["snow", 7], ["city", 4], ["snow", 9], ["aurora", 3]].forEach(([kind, many], i) => add(at(2026, 11, 21 - i * 2), many, kind));   // what the page opens on
  for (let d = 0; d < 9; d++) add(at(2023, 7, 11 + d), int(24, 60), pick(["mountains", "sea", "mountains", "aurora"]), "Iceland 2023");
  for (let d = 0; d < 5; d++) add(at(2025, 1, 14 + d), int(18, 44), pick(["snow", "aurora", "snow"]), "Ski week");
  for (let i = 0; i < 9; i++) add(at(2026, int(8, 11), int(1, 20)), int(2, 9), "coffee", "Recipes");
  for (let i = 0; i < 12; i++) add(at(2026, 11, int(1, 21)), int(2, 6), "shot", "Render tests");
  for (let i = 0; i < 16; i++) add(at(2026, 11 - i % 4, int(1, 21)), int(1, 4), "shot", "Screenshots");
  for (let i = 0; i < 11; i++) add(at(2026 - i % 4, int(0, 10), int(1, 28)), 2, "wall", "Wallpapers");
  for (const p of photos) if (p.folder === "Screenshots" || p.folder === "Render tests") p.scene = "shot", p.ar = 1.6;
                          else if (p.folder === "Wallpapers") p.scene = "wall", p.ar = 1.6;
                          else if (p.scene === "shot") p.scene = "city";
  // Some in the trash, by when they were deleted (30 days ago or earlier are gone for good)
  for (let i = 0; i < 26; i++) { const p = pick(photos); if (p.folder !== "Wallpapers") p.deleted = TODAY - Math.floor(i * 1.1) * DAY - 36e5; }
  photos.sort((a, b) => b.t - a.t);

  const OWN = ["Screenshots", "Wallpapers"];        // always there, and off the timeline
  const folders = ["Cottage", "Garden", "Iceland 2023", "Recipes", "Ski week"].map(name => ({ name, hidden: false }));
  folders.push({ name: "Render tests", hidden: true });
  const isHidden = name => folders.some(f => f.name === name && f.hidden);
  // What a sidebar row shows: "timeline", "trash", or a folder's name
  function view(id) {
    if (id === "trash") return photos.filter(p => p.deleted).sort((a, b) => b.deleted - a.deleted);
    if (id === "timeline") return photos.filter(p => !p.deleted && !OWN.includes(p.folder) && !isHidden(p.folder));
    return photos.filter(p => !p.deleted && p.folder === id);
  }
  return { TODAY, DAY, rng, photos, folders, OWN, view, daysLeft: p => 30 - Math.floor((TODAY - p.deleted) / DAY) };
})();

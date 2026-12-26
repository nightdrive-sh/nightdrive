// The route as it is now and what follows from it: the ways, the charge at each place, the charging stops proposed, the
// disturbances and the steps. Every sidebar (views.js) draws from this alone, so they tell the same.
"use strict";
const S = { route: "long", mode: "car", way: 0, start: 100, winter: true, places: [], open: "", page: "route", more: false, ends: false, idea: null, cur: "", undo: [], asked: 0 };
const time = min => { const all = Math.max(1, Math.round(min)), h = Math.floor(all / 60); return h ? `${h} h ${all % 60} min` : `${all} min`; };
const dist = km => km < 1 ? `${Math.round(km * 1000)} m` : `${km < 99.95 ? km.toFixed(1) : Math.round(km)} km`;
const letter = i => String.fromCharCode(65 + i);
const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;

const Trip = {
  get r() { return ROUTES[S.route]; },
  open(id) { Object.assign(S, { route: id, way: 0, start: this.r && ROUTES[id].start, places: ROUTES[id].places.map(([name, f]) => ({ name, f })), open: "", page: "route", more: false, ends: false, idea: null, cur: "", undo: [] }); },
  get byCar() { return S.mode === "car"; },
  // With stops there are no alternatives, as the route service gives none then
  get ways() { const all = this.r[S.mode] || []; return S.places.length > 2 ? all.slice(S.way, S.way + 1).concat(all.slice(0, 1)).slice(0, 1) : all; },
  get way() { return this.ways[S.places.length > 2 ? 0 : S.way] || this.ways[0] || null; },
  // The way gone through: how far each place is along it
  path(way, places = S.places) { let km = 0; return places.map((p, i) => ({ p, km: km += i ? Math.abs(p.f - places[i - 1].f) * way.km : 0 })); },
  // Where along it a spot of the way is passed, and between which places: on the way back a second time
  passings(way, f, places = S.places) {
    const path = this.path(way, places);
    return path.slice(1).map((b, k) => ({ a: path[k], b, i: k + 1 })).filter(({ a, b }) => (f - a.p.f) * (f - b.p.f) <= 0 && a.p.f !== b.p.f).map(({ a, i }) => ({ km: a.km + Math.abs(f - a.p.f) * way.km, i }));
  },
  passes(way, f, places) { return this.passings(way, f, places)[0] || null; },
  get each() { return CAR.use * (1 + (S.winter ? WINTER / 100 : 0)) / CAR.usable; },      // per cent for each km
  filling(from, to, kw) { return Math.max(0, to - from) * CAR.usable / 100 / (Math.min(kw, CAR.dc) * .82) * 60 + 5; },
  charge(way, places = S.places) {
    let left = S.start, km = 0, out = null, spent = 0; const at = [], there = [];
    this.path(way, places).forEach(({ p, km: to }, i) => {
      const takes = (to - km) * this.each;
      if (out === null && takes > left) out = km + left / this.each;
      left -= takes; km = to; at.push(out === null ? Math.round(left) : null); there.push(null);
      if (p.to && out === null) { const min = p.to > left ? this.filling(left, p.to, p.kw) : 0; there[i] = { to: p.to, min }; spent += min; left = Math.max(left, p.to); }
    });
    return { at, there, out, min: spent, end: at[at.length - 1], lasts: at.every(v => v !== null && v >= LEAST) };
  },
  // The stops with which the car gets there: as far as the charge goes, then only what the next one takes
  plan(way) {
    const places = S.places.filter(p => !p.planned), path = this.path(way, places), end = path[path.length - 1].km, stops = [];
    const all = this.r.chargers.flatMap(([f, name, kw]) => this.passings(way, f, places).map(at => ({ f, name, kw, ...at }))).sort((a, b) => a.km - b.km);
    let km = 0, left = S.start;
    while (left - (end - km) * this.each < LEAST) {
      const c = all.filter(c => c.km > km + 5 && left - (c.km - km) * this.each >= LEAST).pop();
      if (!c) return { stops: [], trouble: "This charge doesn’t reach a charger on the way." };
      const arrive = Math.round(left - (c.km - km) * this.each), last = (end - c.km) * this.each + LEAST + 1;
      const next = all.filter(o => o.km > c.km && (o.km - c.km) * this.each + LEAST <= 80).pop();
      const leave = Math.ceil(last <= 80 ? last : next ? (next.km - c.km) * this.each + LEAST : 80);
      stops.push({ ...c, arrive, leave, min: this.filling(arrive, leave, c.kw) }); km = c.km; left = leave;
    }
    return { stops, min: stops.reduce((n, s) => n + s.min, 0), end: Math.round(left - (end - km) * this.each) };
  },
  // All a sidebar shows, worked out once for each drawing
  now() {
    const way = this.way, car = this.byCar && !!way;
    if (!way) return { way: null, ways: [], trouble: "That is too far on foot: about 100 km at most.", traffic: [], places: S.places };
    const ways = this.ways.map(w => { const c = car ? this.charge(w) : null, km = this.path(w).pop().km; return { ...w, km, min: w.min * km / w.km, charge: c, needs: !!c && !c.lasts }; });
    const picked = ways[S.places.length > 2 ? 0 : S.way] || ways[0], charge = picked.charge, needs = picked.needs;
    const plan = needs ? this.plan(way) : null, added = S.places.filter(p => p.planned).length;
    const traffic = !car || S.way > 0 ? [] : this.r.traffic.map(t => ({ ...t, ...this.passes(way, t.f) })).filter(t => t.i);
    const chargers = !car ? [] : this.r.chargers.map(([f, name, kw, free, total, price]) => ({ f, name, kw, free, total, price, ...this.passes(way, f) })).filter(c => c.i).sort((a, b) => a.km - b.km);
    return { way, ways, picked, at: ways.indexOf(picked), car, charge, needs, plan, added, traffic, chargers, path: this.path(way), places: S.places };
  },
  steps(way) {
    const path = this.path(way), road = way.via.split(" / ")[0], on = /^\d/.test(road) ? "road " + road : road;
    return path.slice(1).map(({ p, km }, i) => {
      const far = km - path[i].km, part = (share, text, glyph) => ({ text, glyph, km: far * share });
      return { from: letter(i), to: letter(i + 1), km: far, min: way.min * far / way.km, list: [part(.01, "Drive north on Koulukatu".replace("Drive", S.mode === "car" ? "Drive" : S.mode === "bike" ? "Bike" : "Walk"), "arrow-up"), part(.03, "At the roundabout, take the 2nd exit", "rotate-cw"),
        part(.62, `Turn right onto ${on}`, "arrow-right"), part(.3, `Keep left to stay on ${on}`, "arrow-left"), part(.04, "Turn right onto Asematie", "arrow-right"), { text: `You have arrived at ${p.name}`, glyph: "map-pin", km: 0, place: p, i: i + 1 }] };
    });
  },
  // Changes, each with its Undo
  keep(say) { S.undo.push(JSON.stringify([S.places, S.way])); toast(say, true); },
  back() { const was = S.undo.pop(); if (was) { [S.places, S.way] = JSON.parse(was); toast("Undone"); } },
  put(p) { const way = this.way, spot = this.passes(way, p.f); if (S.places.length >= 10) return toast("A route can have up to 8 stops"); this.keep(`${p.name} added as a stop`); S.places.splice(spot ? spot.i : S.places.length - 1, 0, p); },
  ask() { const [name, f] = ASKED[S.asked++ % ASKED.length]; if (S.places.length >= 10) return toast("A route can have up to 8 stops"); this.keep(`${name} added as a stop`); S.places.splice(-1, 0, { name, f }); },
  charging() {
    const n = this.now(); if (!n.plan || n.plan.trouble) return;
    this.keep(plural(n.plan.stops.length, "charging stop") + (n.added ? " in the old ones’ place" : " added")); S.places = S.places.filter(p => !p.planned);
    [...n.plan.stops].reverse().forEach(s => S.places.splice(s.i, 0, { name: s.name, f: s.f, kw: s.kw, to: s.leave, planned: true }));
  },
  remove(i) { if (S.places.length < 3) return toast("A route needs a start and a destination"); this.keep(`${S.places[i].name} removed from the route`); S.places.splice(i, 1); },
  move(i, d) { const j = i + d; if (j < 0 || j >= S.places.length) return i; S.undo.push(JSON.stringify([S.places, S.way])); S.places.splice(j, 0, S.places.splice(i, 1)[0]); return j; },
  swap() { S.places.reverse(); },
  get returnable() { return S.places[0].name !== S.places[S.places.length - 1].name; },
  home() { this.keep(`Returns to ${S.places[0].name}`); S.places.push({ ...S.places[0] }); },
  suggest(kind) {
    const n = this.now(); if (!n.way) return;
    if (kind === "charge" && n.needs) { S.idea = null; showCharging(); return; }
    S.idea = S.idea && S.idea.kind === kind ? null : { kind, i: 0 };
  },
  get suggested() { if (!S.idea) return null; const k = IDEAS[S.idea.kind], [name, f, what] = k.list[S.idea.i % k.list.length]; return { name, f, what, glyph: k.glyph, many: k.list.length }; },
};

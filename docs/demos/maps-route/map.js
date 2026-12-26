// A plain map for the sidebar to sit beside: a made-up land, the ways over it, and on them the marks the app has. Only a
// stage for the sidebar: what is drawn follows from the same state (trip.js).
"use strict";
const Land = {
  // Three ways from the bottom to the top, as curves; a short bike or foot way takes the first
  curves: ["M430 800 C 470 640, 380 560, 455 430 S 590 260, 560 110", "M430 800 C 330 660, 270 520, 330 380 S 470 190, 560 110", "M430 800 C 600 690, 690 560, 650 400 S 640 220, 560 110"],
  lakes: ["M120 560 q60 -70 130 -30 t60 90 q-40 70 -110 50 t-80 -110z", "M690 640 q50 -50 120 -20 t50 100 q-70 50 -130 20 t-40 -100z", "M500 330 q30 -30 60 -8 t10 50 q-40 26 -66 6 t-4 -48z", "M200 190 q70 -50 130 0 t-30 90 q-60 20 -96 -14 t-4 -76z", "M760 250 q40 -60 110 -20 t10 110 q-60 40 -100 0 t-20 -90z"],
  roads: ["M-200 700 C 100 640, 300 720, 430 800 S 900 760, 1300 640", "M-200 330 C 100 380, 260 360, 330 380 S 560 470, 650 400 S 1000 420, 1300 330", "M455 430 L 650 400", "M330 380 L 455 430"],
  towns: [[330, 380, "Kanervakangas"], [650, 400, "Ristijärvi"], [150, 690, "Alakylä"], [820, 460, "Honkakoski"], [240, 110, "Isokuru"]],
  svg: null,
  build(root) {
    root.innerHTML = `<svg viewBox="190 70 620 780" preserveAspectRatio="xMidYMid meet"><g class="land">${this.lakes.map(d => `<path class="lake" d="${d}"/>`).join("")}${this.roads.map(d => `<path class="road" d="${d}"/>`).join("")}${this.towns.map(([x, y, t]) => `<text x="${x}" y="${y + 24}">${t}</text>`).join("")}</g>
      ${this.curves.map((d, i) => `<path class="curve" id="curve${i}" d="${d}"/>`).join("")}<g id="marks"></g></svg><div id="chip"></div><div id="tile"></div>`;
    this.svg = root.querySelector("svg");
  },
  // The one a way is drawn on: on foot and by bike the first
  spot(f, way = S.way) { const c = this.svg.querySelector("#curve" + way), p = c.getPointAtLength(c.getTotalLength() * f); return [p.x, p.y]; },
  mark(f, cls, inner, act, text) { const [x, y] = this.spot(f); return `<g class="mark ${cls}" transform="translate(${x} ${y})" ${act ? `data-act="${act}"` : ""} ${text ? tip(text) : ""}>${inner}</g>`; },
  glyph: (name, size) => Desk.icon(name).replace("<svg", `<svg x="${-size / 2}" y="${-size / 2}" width="${size}" height="${size}"`),
  draw(n) {
    const many = n.places.length > 2 ? 1 : n.ways.length;
    this.svg.querySelectorAll(".curve").forEach((c, i) => { c.classList.toggle("on", !!n.way && i === S.way); c.classList.toggle("other", !!n.way && i !== S.way && many > 1 && i < many); c.dataset.act = `way:${i}`; });
    const marks = [], disc = (r, cls = "") => `<circle r="${r}" class="${cls}"/>`;
    if (n.way) {
      const all = S.open === "chargers" || S.open === "charging/all";
      if (all) n.chargers.forEach(c => marks.push(this.mark(c.f, "charger" + (c.free ? "" : " taken"), disc(9) + this.glyph("ev-charger", 11), `spot:${c.f}`, `${c.name}, ${c.kw} kW`)));
      if (n.needs) n.plan.stops.forEach(s => marks.push(this.mark(s.f, "charger maybe", disc(13) + this.glyph("ev-charger", 14), `spot:${s.f}`, `${s.name}: ${s.arrive} → ${s.leave} %, ${time(s.min)}`)));
      n.traffic.forEach(t => marks.push(this.mark(t.f, "traffic " + KINDS[t.kind][2], disc(12) + this.glyph(KINDS[t.kind][1], 13), `spot:${t.f}`, `${KINDS[t.kind][0]}: ${t.title}`)));
    }
    // A place passed twice has one mark with both its letters
    const seen = {}; n.places.forEach((p, i) => { (seen[p.f] = seen[p.f] || { p, l: [] }).l.push(letter(i)); });
    Object.values(seen).forEach(({ p, l }) => { const w = 13 + (l.length - 1) * 9; marks.push(this.mark(p.f, "end", `<rect x="${-w}" y="-13" width="${w * 2}" height="26" rx="13"/><text y="4.5">${l.join(", ")}</text><text class="name" x="${w + 7}" y="4.5">${esc(p.name.length > 34 ? p.name.slice(0, 33) + "…" : p.name)}</text>`)); });
    if (S.spot !== null && S.spot !== undefined) marks.push(this.mark(S.spot, "ring", disc(20)));
    const idea = Trip.suggested; if (idea && n.way) marks.push(this.mark(idea.f, "idea", disc(15) + this.glyph(idea.glyph, 15)));
    this.svg.querySelector("#marks").innerHTML = marks.join("");
    this.tile(n, idea); this.chip(n);
  },
  // The suggested stop's tile (SuggestTile): on the map, as now, whichever the sidebar
  tile(n, idea) {
    const box = document.getElementById("tile"); box.className = idea && n.way ? "on" : ""; if (!idea || !n.way) return;
    const at = Trip.passes(n.way, idea.f);
    box.innerHTML = `<h3>${Desk.icon(idea.glyph, 16)}${esc(idea.name)}</h3><p>${at ? dist(at.km) + " from the start · " : ""}4 min more</p><p>${idea.what}</p><div>${P.button("check", "Accept", "accept", "Put it on the route", "n", "strong")}${idea.many > 1 ? P.button("repeat", "Change", "change", "Another one", "⇧X") : ""}${P.icon("x", "drop", "Close", "Esc")}</div>`;
  },
  // The route in a line while the sidebar is away (RouteChip): the new ways have Add stop's menu in it, today's its buttons
  chip(n) {
    const box = document.getElementById("chip"), old = S.view === "now"; if (!n.way) { box.innerHTML = `<div class="crow">${n.trouble}</div>`; return; }
    const c = n.charge, min = n.picked.min + (n.needs && !old ? n.plan.min || 0 : c ? c.min : 0);
    box.innerHTML = `<div class="crow" data-act="side">${Desk.icon(GLYPH[S.mode], 17)}<b>${time(min)}  ·  ${dist(n.picked.km)}${c && !n.needs ? `  ·  ~${c.end} %` : old && c ? "  ·  no charge" : ""}${n.places.length > 2 ? `  ·  ${plural(n.places.length - 2, "stop")}` : ""}</b>${n.needs && !old ? P.red(c.out) : ""}${P.icon("x", "close", "Close route", "Esc")}</div><div class="crow under">${old ? VIEWS.now.ideas(n) : `${P.adder(n)}${P.add(n, "small", "charging ")}`}</div>`;
  },
};

// The sidebars to pick from, and the one there is now. Each is a whole of its own: { name, about, html(n), where }, where
// `where` tells for each thing in today's sidebar where it is in this one (the notes beside the window show it).
"use strict";
const VIEWS = {
  // Everything after the ways is a row of the same form, one open at a time
  rows: {
    name: "Rows", about: "The ways are a line each, and only the picked one tells more. All the rest is one row a matter: closed it says how things are, a click opens it.",
    way(n, w, i) {
      const on = i === n.at, more = on && w.needs && !n.plan.trouble ? `${time(w.min + n.plan.min)} with charging` : "";
      const lead = w.min + (w.charge && !w.needs ? w.charge.min : 0);
      return `<div class="way${on ? " on" : ""}" data-row="way:${i}" data-act="way:${i}"><div><b>${time(lead)}</b><span>${dist(w.km)} · ${esc([/^\d/.test(w.via) ? "via " + w.via : w.via, w.also].filter(t => t).join(" · "))}</span></div>${w.needs ? P.red(w.charge.out) : ""}${more ? `<p>${more}</p>` : ""}</div>`;
    },
    html: n => P.title(P.icon("x", "close", "Close route", "Esc", "end")) + P.places(n) + `<div class="tools">${P.adder(n)}${P.icon("arrow-up-down", "swap", "Reverse route", "b")}<span></span>${P.modes("glyphs")}</div>`
      + (n.trouble ? `<p class="words bad">${n.trouble}</p>` : `<div class="ways">${n.ways.map((w, i) => VIEWS.rows.way(n, w, i)).join("")}</div><div class="folds">`
        + (n.car ? P.fold("charging", "ev-charger", n.needs ? "danger" : "", "Charging", n.needs ? "" : P.charging(n), () => P.start("At the start") + (n.needs ? P.stops(n) + (n.plan.trouble ? "" : `<p class="words">About ${n.plan.end} % on arrival. Times are estimates.</p>`) : "")
          + P.fold("charging/all", "list", "", "All chargers on the way", String(n.chargers.length), () => P.chargers(n), { inner: true, keys: "e" }), { sub: n.needs ? P.charging(n) : "", extra: P.add(n, "small") }) : "")
        + (n.traffic.length ? P.fold("traffic", KINDS[n.traffic[0].kind][1], KINDS[n.traffic[0].kind][2], KINDS[n.traffic[0].kind][0] + (n.traffic.length > 1 ? ` and ${n.traffic.length - 1} more` : ""), dist(n.traffic[0].km), () => P.traffic(n)) : "")
        + P.fold("steps", "list", "", "Steps", dist(n.picked.km), () => P.steps(n), { keys: "⇧S" }) + "</div>"),
    where: [["Close ✕", "On the name’s line"], ["Reverse", "Beside Add stop"], ["Add stop, Return to start; Charge, Food, Cafe", "One button, Add stop, and its menu"], ["Car, Bike, Walk", "The same switch, icons only"], ["Charge at start, winter", "In Charging"],
      ["Each way’s red text", "A red icon; the picked way tells the time with charging"], ["The charging plan", "In Charging; how many and how long show when closed, Add stops too"], ["Steps", "A row, closed at first"], ["Chargers", "In Charging, closed at first (e opens it)"], ["Road works, accidents", "A row, only when there are any"]],
  },
  // The way from top to bottom, each thing where it comes on it
  line: {
    name: "On the way", about: "The places, the charging stops and the road works are on one line from the start to the destination, in the order they come. The ways are a switch over it.",
    html(n) {
      if (n.trouble) return P.title(P.icon("x", "close", "Close route", "Esc", "end")) + `<div class="tools">${P.modes("glyphs")}</div>` + P.places(n) + `<p class="words bad">${n.trouble}</p>`;
      const last = n.places.length - 1, spots = [...n.path.map(({ p, km }, i) => ({ km, i, p })), ...(n.needs ? n.plan.stops.map((s, k) => ({ km: s.km, stop: s, k })) : []), ...n.traffic.map((t, k) => ({ km: t.km, t, k }))].sort((a, b) => a.km - b.km || (a.i ?? 99) - (b.i ?? 99));
      const total = n.needs ? n.plan.trouble ? time(n.picked.min) : time(n.picked.min + n.plan.min) : time(n.picked.min + (n.charge ? n.charge.min : 0)), charged = n.needs ? n.plan.min : n.charge ? n.charge.min : 0;
      const node = (cls, mark, row, act, body) => `<div class="node ${cls}" data-row="${row}" data-act="${act}"><s>${mark}</s>${body}</div>`;
      const place = s => {
        const start = s.i === 0 && n.car ? `<button class="chip${S.open === "charging" ? " on" : ""}" data-act="fold:charging" ${tip("Charge at start, winter", "<  >")}>${S.start} %${S.winter ? Desk.icon("snowflake", 12) : ""}</button>` : P.at(n, s.i);
        return node("stop", `<u>${letter(s.i)}</u>`, `place:${s.i}`, `place:${s.i}`, `<div><b>${esc(s.p.name)}</b>${s.i && s.i < last ? `<p>${dist(s.km)}${n.charge && n.charge.there[s.i] ? ` · ${time(n.charge.there[s.i].min)} charging` : ""}</p>` : ""}</div>${start}${n.places.length > 2 ? P.icon("x", `remove:${s.i}`, "Remove from route", "d", "gone") : ""}`)
          + (s.i === 0 && n.car && S.open === "charging" ? `<div class="node under"><s></s>${P.start("At the start")}</div>` : "");
      };
      const adder = `<div class="node adding"><s>${Desk.icon("plus", 14)}</s><button class="quiet" data-act="ask" ${tip("Add a stop before the destination", "n")}>Add stop</button><span></span>${Object.entries(IDEAS).filter(([k]) => k !== "charge" || n.car).map(([k, v]) => P.icon(v.glyph, `idea:${k}`, `Suggest a ${v.one} on the way`, v.key, S.idea && S.idea.kind === k ? "on" : "")).join("")}</div>`;
      return P.title(P.icon("x", "close", "Close route", "Esc", "end")) + `<div class="tools">${P.modes("glyphs")}<span></span>${P.icon("arrow-up-down", "swap", "Reverse route", "b")}</div>`
        + (n.ways.length > 1 ? `<div class="segs lanes">${n.ways.map((w, i) => `<button class="${i === n.at ? "on" : ""}" data-row="way:${i}" data-act="way:${i}"><b>${time(w.min)}</b><span>${esc(w.also ? `${w.via} · ${w.also}` : /^\d/.test(w.via) ? "Via " + w.via : w.via)}</span></button>`).join("")}</div>` : "")
        + `<div class="sum"><b>${total}</b>${n.needs ? P.red(n.charge.out) : ""}<p>${dist(n.picked.km)}${charged ? ` · ${time(charged)} of it charging` : ""}</p></div>`
        + `<div class="line${n.needs ? " needs" : ""}">${spots.map(s => (s.i === last ? adder : "") + (s.p ? place(s)
          : s.stop ? node("maybe", Desk.icon("ev-charger", 14), `stop:${s.k}`, `spot:${s.stop.f}`, `<div><b>${esc(s.stop.name)}</b><p>${dist(s.km)} · ${s.stop.arrive} → ${s.stop.leave} % · ${time(s.stop.min)}</p></div>`)
          : node("note", `<i data-tone="${KINDS[s.t.kind][2]}">${Desk.icon(KINDS[s.t.kind][1], 14)}</i>`, `traffic:${s.k}`, `spot:${s.t.f}`, `<div><b>${KINDS[s.t.kind][0]}</b><p>${dist(s.km)} · ${s.t.until} · ${esc(s.t.title)}</p></div>`))).join("")}</div>`
        + (n.needs ? n.plan.trouble ? `<p class="words warn">${n.plan.trouble}</p>` : `<div class="pad">${P.add(n, "", "charging ")}</div>` : "") + (Trip.returnable ? `<button class="quiet back" data-act="home">${Desk.icon("undo-2", 14)}Return to start</button>` : "")
        + `<div class="folds">${P.fold("steps", "list", "", "Steps", dist(n.picked.km), () => P.steps(n), { keys: "⇧S" })}${n.car ? P.fold("chargers", "ev-charger", "", "All chargers on the way", String(n.chargers.length), () => P.chargers(n), { keys: "e" }) : ""}</div>`;
    },
    where: [["Close ✕", "On the name’s line"], ["Reverse", "Beside Car, Bike, Walk"], ["Add stop; Charge, Food, Cafe", "On the line, before the destination"], ["Return to start", "Under the destination"], ["Car, Bike, Walk", "The same switch, icons only"], ["Charge at start, winter", "On the start’s row: a click on the per cent opens them"],
      ["Each way’s red text", "A red icon beside the picked way’s time"], ["The charging plan", "Each stop in its place on the line, dashed until added; the button under it"], ["Steps, Chargers", "Rows under the line, closed at first"], ["Road works, accidents", "In their place on the line"]],
  },
  // One matter at a time: the route in a line, its time, and under them a page
  pages: {
    name: "Pages", about: "On top always the route in a line and its time. Under them one page at a time: the ways, the charging or the steps. The places open for a change with a click.",
    html(n) {
      const page = S.page === "charging" && !n.car ? "route" : S.page, stops = n.places.length - 2, ends = [n.places[0], n.places[n.places.length - 1]];
      const head = `<div class="trip${S.ends ? " open" : ""}" data-row="ends" data-act="ends" ${tip("Change the places, add a stop")}><span>${esc(ends[0].name)}</span>${Desk.icon("arrow-right", 13)}${stops ? `<em>${plural(stops, "stop")}</em>${Desk.icon("arrow-right", 13)}` : ""}<span>${esc(ends[1].name)}</span><i class="chev">${Desk.icon("chevron-right", 14)}</i></div>`
        + (S.ends ? `<div class="body ends">${P.places(n)}<div class="tools">${P.button("plus", "Add stop", "ask", "Add a stop before the destination", "n", "plain")}${Trip.returnable ? P.button("undo-2", "Return", "home", "Return to start: make the start the destination too", "", "plain") : ""}${P.icon("arrow-up-down", "swap", "Reverse route", "b")}</div></div>` : "");
      const title = P.title(P.icon("x", "close", "Close route", "Esc", "end"));
      if (n.trouble) return title + head + `<div class="tools">${P.modes()}</div><p class="words bad">${n.trouble}</p>`;
      const charged = n.needs ? n.plan.min || 0 : n.charge ? n.charge.min : 0;
      return title + head + `<div class="sum"><b>${time(n.picked.min + charged)}</b>${n.needs ? P.red(n.charge.out) : ""}<p>${dist(n.picked.km)}${charged ? ` · ${time(charged)} of it charging` : ""}</p></div>`
        + `<div class="tools tabs">${P.segs([["page:route", "Route"], ...(n.car ? [["page:charging", "Charging", "", n.needs, "e"]] : []), ["page:steps", "Steps", "", false, "⇧S"]], "page:" + page)}</div>`
        + (page === "route" ? `<div class="tools">${P.modes()}</div><div class="ways">${n.ways.map((w, i) => `<div class="way${i === n.at ? " on" : ""}" data-row="way:${i}" data-act="way:${i}"><div><b>${time(w.min)}</b><span>${dist(w.km)} · ${esc([/^\d/.test(w.via) ? "via " + w.via : w.via, w.also].filter(t => t).join(" · "))}</span></div>${w.needs ? P.red(w.charge.out) : ""}</div>`).join("")}</div>`
          + (n.traffic.length ? `<h4>On the way</h4>${P.traffic(n)}` : "") + `<h4>Suggest a stop</h4><div class="chips">${VIEWS.now.ideas(n)}</div>`
          : page === "charging" ? P.start() + (n.needs ? `<h4>${plural(n.plan.stops.length, "stop")} needed</h4>${P.stops(n)}<div class="pad">${P.add(n)}</div>` : `<p class="words">About ${n.charge.end} % on arrival${n.added ? `, with ${plural(n.added, "charging stop")} on the route` : ": no need to charge on the way"}.</p>`)
            + `<div class="folds">${P.fold("chargers", "list", "", "All chargers on the way", String(n.chargers.length), () => P.chargers(n), { keys: "e" })}</div>`
          : P.steps(n));
    },
    where: [["Close ✕", "On the name’s line"], ["The places, Add stop, Return to start, Reverse", "Behind the route’s line: a click opens them"], ["Car, Bike, Walk; the ways", "On the page Route"], ["Charge, Food, Cafe", "On the page Route, under the ways"], ["Charge at start, winter, the charging plan", "On the page Charging, with a red dot when needed"],
      ["Each way’s red text", "A red icon; the time over the pages has the charging in it"], ["Steps", "A page"], ["Chargers", "On the page Charging, closed at first"], ["Road works, accidents", "On the page Route"]],
  },
  // As it is in the app on 26.12.2026, before #6075 and #6077, to compare with
  now: {
    name: "As it is now", about: "Today’s sidebar, to compare with: the red texts on every way, Steps open at once. Road works are as #6064 is making them.",
    ideas: n => Object.entries(IDEAS).filter(([k]) => k !== "charge" || n.car).map(([k, v]) => P.button(v.glyph, v.label, `idea:${k}`, `Suggest a ${v.one} on the way`, v.key, S.idea && S.idea.kind === k ? "lit" : "")).join(""),
    at: (n, i) => n.charge && i && n.charge.at[i] === null ? '<em class="bad">No charge</em>' : P.at(n, i),
    html: n => P.title("") + `<div class="withside">${P.places(n, VIEWS.now.at)}<div>${P.icon("x", "close", "Close route", "Esc", "end")}${P.icon("arrow-up-down", "swap", "Reverse route", "b", "end")}</div></div>
      <div class="mores"><button class="quiet" data-act="ask" ${tip("Add a stop before the destination", "n")}>${Desk.icon("plus", 15)}Add stop</button>${Trip.returnable ? `<button class="quiet" data-act="home" ${tip("Make the start the destination too")}>${Desk.icon("undo-2", 15)}Return to start</button>` : ""}</div><div class="tools">${P.modes()}</div>`
      + (n.trouble ? `<p class="words bad">${n.trouble}</p>` : (n.car ? P.start() : "") + n.ways.map((w, i) => `<div class="oldway${i === n.at ? " on" : ""}" data-row="way:${i}" data-act="way:${i}">${Desk.icon(GLYPH[S.mode], 16)}<div><b>${time(w.min + (w.charge ? w.charge.min : 0))}  ·  ${dist(w.km)}</b><p>Via ${esc(w.via)}${w.also ? " · " + w.also : ""}</p>${w.charge ? `<p class="${w.needs && w.charge.end === null ? "bad" : ""}">${w.charge.end === null ? `Not enough charge: about ${Math.round(w.charge.out / 10) * 10} km` : `About ${w.charge.end} % on arrival`}${w.charge.min ? ` · ${time(w.charge.min)} charging` : ""}${S.winter ? ` · winter +${WINTER} %` : ""}</p>` : ""}</div></div>`).join("")
        + `<div class="chips">${VIEWS.now.ideas(n)}</div>` + (n.needs ? (n.plan.trouble ? "" : `<p class="head">Needs charging: ${P.charging(n)}</p>`) + P.stops(n) + P.total(n) + `<div class="pad">${P.add(n)}</div>` : "") + P.traffic(n)
        + (n.car ? `<div class="tools">${P.segs([["side:steps", "Steps", "list"], ["side:chargers", "Chargers", "ev-charger", false, "e"]], S.open === "chargers" ? "side:chargers" : "side:steps")}</div>` : "") + (S.open === "chargers" && n.car ? P.chargers(n) : P.steps(n))),
    where: [],
  },
};

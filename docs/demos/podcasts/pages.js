// The pages: each gives its header (title, sub, actions) and its body for a Device. The choices still open (Picks) are
// read here, so switching one redraws both devices.
"use strict";
const Picks = { news: "list", player: "bar", nav: "menu", claude: "page", files: "queue" };

const Claude = {
  said: "", busy: false, found: null,
  ask(words, now) {
    this.said = words; this.found = null; this.busy = !now; if (!now) Store.changed();
    const done = () => { this.busy = false; this.found = INTERESTS.find(i => i.words.test(words)) || { label: "", picks: [["midnight", "Hard to say from that, so here is one most people finish."], ["tundra", "And something quiet beside it."]] }; Store.changed(); };
    now ? done() : setTimeout(done, 1300);
  },
  // The answer: a line and the cards. The same on its own page and under the search's results
  answer(d) {
    if (this.busy) return `<div class="busy">${icon("sparkles", 16)}Looking for podcasts about “${esc(this.said)}”…</div>`;
    if (!this.found) return "";
    const f = this.found, line = f.label ? `You like ${f.label}. ${f.picks.length === 3 ? "Three" : "Two"} to try; listen before you subscribe.` : "Two to try; tell me more and I’ll look closer.";
    return `<p class="said">${line}</p><div class="sugs">${f.picks.map(([id, why]) => Parts.suggestion(POD[id], why, d)).join("")}</div>`;
  },
};
const field = (id, hint, value, ic) => `<label class="field">${icon(ic, 17)}<input id="${id}" placeholder="${hint}" value="${esc(value)}" autocomplete="off" spellcheck="false"></label>`;
const empty = (ic, b, t) => `<div class="empty">${icon(ic, 30)}<b>${b}</b><span>${t}</span></div>`;
const offline = d => d.phone && !S.net;

const Pages = {
  news: d => {
    const list = Store.news(), days = [];
    list.forEach(e => { const n = dayOf(e); if (!days.length || days[days.length - 1][0] !== n) days.push([n, []]); days[days.length - 1][1].push(e); });
    const body = !list.length ? empty("check", "All heard", "New episodes come here by themselves")
      : Picks.news === "cards" ? `<div class="cards">${list.map(e => Parts.card(e, d)).join("")}</div>`
      : days.map(([n, es]) => `<h3>${n}</h3>${es.map(e => Parts.row(e, d)).join("")}`).join("");
    return { title: "New episodes", sub: offline(d) ? "Offline · the downloaded ones play" : count(list.length, "episode"), body };
  },
  queue: d => {
    const es = S.queue.map(id => EP[id]), total = es.reduce((n, e) => n + Store.left(e), 0);
    const here = es.filter(e => S.files[e.id] === 1).length;
    return { title: "Up Next", sub: es.length ? `${count(es.length, "episode")} · ${mins(total)}${d.phone ? ` · ${here} on the phone` : ""}` : "",
      body: es.length ? `<div class="queue">${es.map(e => Parts.row(e, d, { grip: true })).join("")}</div>` : empty("list-music", "Nothing next", "Add an episode with " + (d.phone ? "its list button" : "Q")) };
  },
  pods: () => { const ps = PODS.filter(p => p.sub); return { title: "Podcasts", sub: count(ps.length, "podcast"), body: `<div class="grid">${ps.map(p => `<div class="pod" data-act="podcast" data-pod="${p.id}">${Covers.img(p)}<b>${esc(p.name)}</b><span>${esc(p.by)}</span></div>`).join("")}</div>` }; },
  podcast: (d, { pod }) => {
    const p = POD[pod], e = p.episodes.find(x => !S.played.has(x.id)) || p.episodes[0], on = S.playing === e.id && S.running && S.on === d.id;
    return { title: p.name, deep: true, bare: true, body: `<div class="hero">${Covers.img(p)}<div class="t"><h1>${esc(p.name)}</h1><span>${esc(p.by)} · ${p.cat}</span><p>${esc(p.about)}</p>
      <div class="btns">${Parts.subBtn(p, "big")}<button class="btn big" data-act="play" data-ep="${e.id}">${icon(on ? "pause" : "play", 15)}${on ? "Pause" : S.place[e.id] ? "Continue" : "Play the newest"}</button></div></div></div>
      <h3>Episodes</h3>${p.episodes.map(x => Parts.row(x, d, { podcast: false, day: true })).join("")}` };
  },
  episode: (d, { ep }) => {
    const e = EP[ep], f = S.files[ep], q = S.queue.includes(ep), on = S.playing === ep && S.running && S.on === d.id;
    const word = f == null ? "Download" : f === 1 ? "On the phone" : f ? `${Math.round(f * 100)} %` : "Waiting";
    return { title: e.title, deep: true, bare: true, body: `<div class="hero ephero">${Covers.img(e.pod)}<div class="t"><span class="link" data-act="podcast" data-pod="${e.pod.id}">${esc(e.pod.name)}</span><h1>${esc(e.title)}</h1><span>${dayOf(e)} · ${Parts.time(e)}</span></div></div>
      <div class="btns"><button class="btn big strong" data-act="play" data-ep="${ep}">${icon(on ? "pause" : "play", 15)}${on ? "Pause" : S.place[ep] ? "Continue at " + clock(S.place[ep]) : "Play"}</button>
      <button class="btn big" data-act="${q ? "unqueue" : "enqueue"}" data-ep="${ep}">${icon(q ? "check" : "list-plus", 16)}${q ? "In Up Next" : "Up Next"}</button>
      ${d.phone ? `<button class="btn big" data-act="download" data-ep="${ep}">${f > 0 && f < 1 ? Parts.ring(ep, f) : icon(f === 1 ? "check" : "arrow-down-to-line", 16)}<span ${f < 1 ? `data-pct="${ep}"` : ""}>${word}</span></button>` : ""}</div>
      <p class="notes">${esc(e.about)}</p><p class="notes dim">${esc(e.pod.about)}</p>${d.phone && f === 1 ? `<p class="notes dim">${Math.round(e.secs / 60 * .9)} MB on the phone. It goes by itself once heard.</p>` : ""}` };
  },
  search: d => {
    const q = d.query.trim(), with_ = Picks.claude === "search";
    if (offline(d)) return { title: "Search", sub: "", body: empty("wifi-off", "No network", "What is downloaded still plays") };
    const hit = q ? PODS.filter(p => (p.name + p.by + p.cat + p.about).toLowerCase().includes(q.toLowerCase())) : [];
    const cats = [...new Set(PODS.map(p => p.cat))];
    const ask = with_ && q ? (Claude.said === q && (Claude.busy || Claude.found) ? `<h3>Claude suggests</h3>${Claude.answer(d)}` : `<button class="askrow" data-act="askclaude">${icon("sparkles", 17)}<span>Ask Claude for podcasts about “${esc(q)}”</span><kbd>⏎</kbd></button>`) : "";
    return { title: "Search", sub: "", body: field("q", with_ ? "A podcast, a maker, or what you’re into" : "A podcast, a maker or a topic", d.query, "search")
      + (q ? (hit.length ? `<h3>Podcasts</h3>${hit.map(Parts.found).join("")}` : `<p class="said dim">No podcast by that name.</p>`) + ask
           : `<h3>Topics</h3><div class="chips">${cats.map(c => `<button data-act="topic" data-words="${c}">${c}</button>`).join("")}</div>`) };
  },
  claude: d => ({ title: "For you", sub: "Claude suggests podcasts by what you’re into", body: offline(d) ? empty("wifi-off", "No network", "Suggestions need it")
    : field("say", "What are you into?", Claude.said, "sparkles") + (Claude.said ? Claude.answer(d) : `<div class="chips">${["I like games", "Space, but calm", "A good mystery", "Something to fall asleep to"].map(c => `<button data-act="interest" data-words="${c}">${c}</button>`).join("")}</div>`) }),
};

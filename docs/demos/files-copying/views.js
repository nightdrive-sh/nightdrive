// The three places a copy can show in, and today's toast. Each gives HTML for its own spot in the window: foot (the
// sidebar's), under (below the list), head (the header) and toast.
"use strict";
const esc = t => String(t).replace(/[&<>"]/g, m => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[m]);
const bar = c => `<div class="bar"><i style="width:${100 * c.done / c.total}%"></i></div>`;
const stop = c => c.up ? "" : `<button class="stop" data-act="stop:${c.id}">Stop</button>`;
// What a click on a copy opens. Fixed in size: only the words in it change
const details = c => c.up ? `<p class="more">Copied to this disk, and going up to the drive in the background, also with Files closed. The number is all that waits for the drive, not only this copy.</p>` : `<dl><dt>File</dt><dd class="file">${esc(c.file)}</dd><dt>Done</dt><dd>${size(c.done)} of ${size(c.total)}</dd><dt>Speed</dt><dd>${Math.round(c.speed / 1e6)} MB/s</dd>
  <dt>From</dt><dd>${esc(c.from)}</dd><dt>To</dt><dd>${esc(c.into)}</dd></dl>`;
const card = (c, cls) => `<div class="card ${cls}" data-card><h3>${esc(title(c))}</h3>${bar(c)}<p>${status(c)}</p>${details(c)}</div>`;

const sideRow = c => `<div class="copy" data-act="open:${c.id}"><div class="top"><b>${esc(title(c))}</b>${c.up ? "" : `<button class="x" title="Stop" data-act="stop:${c.id}">${Desk.icon("x", 13)}</button>`}</div>
  ${bar(c)}<p>${status(c)}</p>${S.open === c.id ? card(c, "beside") : ""}</div>`;
const lineRow = c => `<div class="line" data-act="open:${c.id}"><span class="words"><b>${esc(title(c))}</b><em>&nbsp;· ${status(c)}</em></span>${bar(c)}${stop(c)}${S.open === c.id ? card(c, "above") : ""}</div>`;

const VIEWS = {
  side: { name: "A Sidebar", about: "A row for each copy at the sidebar’s foot, under the places. A click opens what is being copied, how fast and where to. In a window too narrow for the sidebar the copies are a line at the bottom.",
    good: "In a place of its own, seen in every folder; the list keeps its height. No room is taken when nothing is copied.", bad: "A narrow window shows it in another place.",
    foot: cs => cs.map(sideRow).join(""), under: (cs, narrow) => narrow ? cs.map(lineRow).join("") : "" },
  line: { name: "B Status line", about: "A line for each copy under the list, everything on one line. A click opens the details over it.",
    good: "The same place in every width, and room for the words and a long bar.", bad: "The list gets shorter by a line when a copy starts, and back when it ends.",
    under: cs => cs.map(lineRow).join("") },
  ring: { name: "C Ring", about: "A ring in the header, as a browser’s downloads. A click opens the list of copies, each with its bar and Stop.",
    good: "The smallest: nothing else in the window changes.", bad: "The time left and Stop are a click away, and two copies share a ring.",
    head: cs => { if (!cs.length) return ""; const p = cs.reduce((n, c) => n + c.done, 0) / cs.reduce((n, c) => n + c.total, 0), len = 2 * Math.PI * 8.5;
      return `<div class="ringed"><button class="hb ${S.open !== null ? "on" : ""}" data-act="list"><svg width="22" height="22" viewBox="0 0 22 22"><circle cx="11" cy="11" r="8.5"/><circle class="v" cx="11" cy="11" r="8.5" stroke-dasharray="${p * len} ${len}" transform="rotate(-90 11 11)"/></svg></button>
        ${S.open !== null ? `<div class="card under" data-card>${cs.map(c => `<div class="item"><div class="top"><h3>${esc(title(c))}</h3>${stop(c)}</div>${bar(c)}<p>${status(c)}</p>${c.up ? "" : `<p class="file">${esc(c.file)}</p>`}</div>`).join("")}</div>` : ""}</div>`; } },
  now: { name: "Now", about: "The toast there is today, as wide as the file’s name. Two copies write to it in turns, and its Stop stops the one that wrote last.",
    good: "", bad: "", toast: all => { const cs = all.filter(c => !c.up), c = cs[S.tick % cs.length]; return c ? `<span>${c.verb} ${esc(c.file)} – ${pct(c)} %</span>${stop(c)}` : ""; } },
};

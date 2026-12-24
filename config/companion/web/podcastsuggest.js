// For you in Podcasts (#5742, protocol.md › Podcasts): say what you are into, and Claude suggests a few podcasts, each on
// a card with its newest episode to hear before subscribing. Asked under /api/ask, which the iOS app sends to the
// computer or, with it off, to the Hub's Ask Claude; the answer can take half a minute, so it is asked for until it is there.
import { esc, post } from "./api.js";
import { glyph } from "./glyph.js";
import { coverHtml, playButton } from "./podcastrows.js";
import { bridge, data, day, left, look, playable, plays, toggle } from "./podcastsdata.js";

const EVERY_MS = 1500;
const GIVE_UP = 8;              // looks in a row that didn't come through (a network that changed under it)
const IDEAS = ["I like games", "Space, but calm", "A good mystery", "Something to fall asleep to"];
let sug = { say: "", state: "", found: [], error: "" };
let timer = 0, misses = 0, tell = () => {}, turn = 0;
export function onSuggested(fn) { tell = fn; }

async function follow(mine = turn) {
  clearTimeout(timer);
  let got = null;
  try {
    const r = await fetch("/api/ask/podcasts");
    if (r.ok) got = await r.json();
  } catch { /* tried again */ }
  if (mine !== turn) return;            // asked something else meanwhile
  if (got && (got.say === sug.say || !sug.say)) { misses = 0; sug = got; tell(); }
  else if (got) { sug = { ...sug, state: "failed", error: "Claude's answer went missing: ask again" }; tell(); }      // another machine answers now
  else if (++misses >= GIVE_UP) { sug = { ...sug, state: "failed", error: "Claude is out of reach: ask again" }; tell(); }
  if (sug.state === "asking") timer = setTimeout(follow, EVERY_MS, mine);
}

export async function askFor(say) {
  const mine = ++turn;
  say = say.trim().split(/\s+/).join(" ");       // as the server keeps it (podcastsuggest.py), which follow() compares
  clearTimeout(timer);
  misses = 0;
  sug = { say, state: "asking", found: [], error: "" };
  tell();
  const country = (navigator.language || "").split("-")[1] || "";
  const ok = await post("/api/ask/podcasts", { say, ...(/^[A-Z]{2}$/i.test(country) ? { country } : {}) });      // its toast says why not
  if (mine !== turn) return;
  if (ok) return follow(mine);
  sug = { ...sug, state: "failed", error: "Claude can't be asked now. It needs your computer on, or Ask Claude on the Hub." };
  tell();
}
// The page opened: what was asked before (another load of the page, another device) shows again
export function lastAsked() { if (!sug.say) follow(); }

export const suggestedPodcast = id => id ? sug.found.find(p => p.id === id) : null;
export const suggestedEpisode = ep => sug.found.find(p => p.newest.id === ep)?.newest || {};

// The app plays only what it knows: the podcast's feed is read there first
export async function playSuggested(p) {
  const e = p.newest;
  if (!plays(e) && playable(e)) {
    try { await look(p.feed); } catch { /* the player says why it can't */ }
  }
  toggle(e);
}

function card(p) {
  const e = p.newest, on = data.podcasts.some(s => s.id === p.id);
  return `<div class="pd-sug" data-sug="${esc(p.id)}"><button class="pd-sug-top" data-act="sug-all">${coverHtml(p.image)}
      <span class="af-t"><b>${esc(p.title)}</b><span>${esc([p.author, p.genre].filter(Boolean).join(" · "))}</span><span class="pd-sug-about">${esc(p.about)}</span></span></button>
    ${p.why ? `<p class="pd-why">${glyph("sparkles")}<span>${esc(p.why)}</span></p>` : ""}
    <div class="pd-try${plays(e) ? " playing" : ""}" data-ep="${esc(e.id)}">${playButton(e)}<span class="af-t"><span>${
      esc(["Newest", day(e.published), left(e)].filter(Boolean).join(" · "))}</span><b>${esc(e.title)}</b></span></div>
    <div class="pd-btns">${on ? `<button class="pill" data-act="sug-unsubscribe">${glyph("check")}<span>Subscribed</span></button>`
      : `<button class="pill main" data-act="sug-subscribe">${glyph("plus")}<span>Subscribe</span></button>`}
      <button class="pill" data-act="sug-all"><span>All episodes</span></button></div></div>`;
}

export function forYouPage() {
  const field = `<form class="pd-find pd-say"><span class="pd-field">${glyph("sparkles")}<input name="q" placeholder="What are you into?"
      autocomplete="off" enterkeyhint="go" maxlength="300" value="${esc(sug.say)}"></span></form>`;
  const say = text => [["empty", `<div class="af-empty">${esc(text)}</div>`]];
  const rest = sug.state === "asking" ? say("Claude looks for podcasts… It can take half a minute.")
    : sug.state === "failed" ? say(sug.error)
    : sug.state === "done" ? sug.found.length ? sug.found.map(p => [p.id, card(p)]) : say("Nothing found for that. Say it another way, or a little more.")
    : [["ideas", `<div class="pd-ideas">${IDEAS.map(i => `<button class="pill" data-act="say">${esc(i)}</button>`).join("")}</div>`],
       ["empty", `<div class="af-empty">Claude suggests podcasts, each with an episode to ${bridge ? "hear" : "look at"} before you subscribe.</div>`]];
  return [["field", field], ...rest];
}

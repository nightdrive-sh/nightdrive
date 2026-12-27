// What each of the Deck view's pages shows (deck.js, #3186), as the desktop window's Rows.qml: the shelf (its artists, or
// its albums), Curated with each album's reason, the genre radios (favourites first), Search's artists, albums and
// songs, the queue after what plays, the history, an artist's albums and an album's tracks. A row says what a tap does
// in its data-* (deck.js acts on them); an album seen in a row is remembered, so its page has a title before its tracks.
import { art, clock, data, esc } from "./deckdata.js";
import { glyph } from "./glyph.js";
import { when } from "./notedata.js";      // the lists' when, as Notes' (the desktop's Regional.relative)

export const albums = new Map();      // uri → { uri, name, artist, artist_id, year, … }

const sortName = n => (n || "").replace(/^the\s+/i, "");
const byName = (a, b) => sortName(a).localeCompare(sortName(b), undefined, { sensitivity: "base" });
const empty = text => `<div class="af-empty">${esc(text)}</div>`;

function albumRow(a, { right = "", note = "", sub = null } = {}) {
  if (!a?.uri) return "";
  albums.set(a.uri, { ...albums.get(a.uri), ...a });
  const line = sub ?? [a.artist, a.year].filter(Boolean).join(" · ");
  return `<button class="af-item dk-row" data-album="${esc(a.uri)}">${art(a.uri)}
    <span class="af-t"><b>${esc(a.name)}</b><span>${esc(line)}</span>${note ? `<em>${esc(note)}</em>` : ""}</span>
    ${right ? `<span class="dk-r${right === "Listened" ? " on" : ""}">${esc(right)}</span>` : ""}${glyph("chevron-right", "dk-go")}</button>`;
}

function artistRow(a, right = "", shelf = false) {
  return `<button class="af-item dk-row" data-artist="${esc(a.id || "")}" data-name="${esc(a.name)}"${shelf ? " data-shelf=\"1\"" : ""}>
    ${a.id ? art(`spotify:artist:${a.id}`, "dk-art round") : `<span class="dk-art round none"></span>`}
    <span class="af-t"><b>${esc(a.name)}</b></span><span class="dk-r">${esc(right)}</span>${glyph("chevron-right", "dk-go")}</button>`;
}

// A track: a tap plays it (and its album on from it, as Deck plays albums), + puts it in the queue
function trackRow(t, albumUri, { n = null, sub = "", playing = false } = {}) {
  return `<div class="af-item dk-row dv-song${playing ? " on" : ""}">
    <button class="dk-tap" data-play-track="${esc(t.uri)}" data-of="${esc(albumUri)}">
      ${n != null ? `<span class="dk-n">${playing ? glyph("audio-lines") : n}</span>` : art(albumUri)}
      <span class="af-t"><b>${esc(t.name || t.title)}</b>${sub ? `<span>${esc(sub)}</span>` : ""}</span>
      <span class="dk-r">${t.duration_ms ? clock(t.duration_ms) : ""}</span></button>
    <button class="dk-icon" data-queue-track="${esc(t.uri)}" data-of="${esc(albumUri)}" aria-label="Add to the queue">${glyph("list-plus")}</button></div>`;
}

function shelf(v) {
  const list = data.library?.shelf || [];
  if (!list.length) return empty("Your shelf is empty: albums you put there on the computer show up here");
  if (v.albums) return [...list].sort((a, b) => byName(a.artist, b.artist) || (a.year || 0) - (b.year || 0)).map(a => albumRow(a)).join("");
  const by = new Map();
  for (const a of list) {
    const id = a.artist_id || a.artist;
    by.set(id, { id: a.artist_id, name: a.artist, n: (by.get(id)?.n || 0) + 1 });
  }
  return [...by.values()].sort((a, b) => byName(a.name, b.name))
    .map(a => artistRow(a, `${a.n} album${a.n === 1 ? "" : "s"}`, true)).join("");
}

function curated() {
  const list = data.library?.curated?.albums || [];
  if (!list.length) return empty("No Curated list yet: Deck on the computer has Claude pick albums from what you play");
  return list.map(a => albumRow(a, { note: a.reason || "", right: data.library.heard?.[a.uri] || "" })).join("");
}

function radio() {
  const list = data.library?.genres || [];
  if (!list.length) return empty(data.library ? "No genre radios" : "Loading…");
  const on = data.playing?.radio?.genre;
  return list.map(g => `<button class="af-item dk-row dk-genre${g.id === on ? " on" : ""}" data-radio="${esc(g.id)}">
    <span class="dk-art none radio">${glyph(g.fav ? "star" : "radio")}</span><span class="af-t"><b>${esc(g.name.replace(/(^|[\s-])(\S)/g, (m, s, c) => s + c.toUpperCase()))}</b></span>
    <span class="dk-r">${g.id === on ? "Playing" : ""}</span>${glyph("play", "dk-go")}</button>`).join("");
}

function history() {
  const list = data.library?.history || [];
  if (!list.length) return empty("Nothing yet: the albums you play show up here");
  return list.map(h => albumRow(h, { right: h.at ? when(new Date(h.at * 1000)) : "", sub: h.artist })).join("");
}

function search(v) {
  if (v.error) return empty(v.error);
  if (v.busy) return empty("Searching…");
  const r = v.results;
  if (!r) return empty("Artists, albums and songs on Spotify");
  const parts = [];
  if (r.artists?.length) parts.push(`<div class="af-day">Artists</div>` + r.artists.slice(0, 6).map(a => artistRow(a, "Artist")).join(""));
  if (r.albums?.length) parts.push(`<div class="af-day">Albums</div>` + r.albums.map(a => albumRow(a)).join(""));
  if (r.songs?.length) {
    for (const s of r.songs) albums.set(s.album.uri, { ...albums.get(s.album.uri), ...s.album });
    parts.push(`<div class="af-day">Songs</div>` + r.songs.map(s => trackRow(s, s.album.uri, { sub: `${s.artist} · ${s.album.name}` })).join(""));
  }
  return parts.join("") || empty("Nothing found");
}

function queue() {
  const p = data.playing;
  const out = [];
  if (p?.title) {
    out.push(`<div class="af-day">Now playing</div><button class="af-item dk-row on" data-album="${esc(p.album_uri || "")}">
      ${art(p.album_uri)}<span class="af-t"><b>${esc(p.title)}</b><span>${esc([p.artist, p.radio ? `${p.radio.name} radio` : p.album].filter(Boolean).join(" · "))}</span></span>
      ${glyph("audio-lines", "dk-go")}</button>`);
  }
  const q = p?.queue || [];
  if (q.length) {
    out.push(`<div class="af-day dk-sech">Next in the queue<button class="dk-link" data-clear>Clear</button></div>`);
    // A tap plays it now, as Enter on it in the desktop's queue (#5434): the tracks before it are skipped
    q.forEach((t, i) => out.push(`<div class="af-item dk-row dv-song dv-qrow">
      <button class="dk-tap" data-jump="${i}" data-track="${esc(t.uri)}">${art(t.album_uri)}
      <span class="af-t"><b>${esc(t.title)}</b><span>${esc(t.artist)}</span></span>
      <span class="dk-r">${t.duration_ms ? clock(t.duration_ms) : ""}</span></button>
      <button class="dk-icon" data-unqueue="${i}" aria-label="Remove from the queue">${glyph("x")}</button></div>`));
  }
  if (!q.length) out.push(empty(p?.title ? "Nothing queued: + on a song or Add to queue on an album puts it here" : "Nothing plays"));
  return out.join("");
}

function artist(v) {
  const list = v.shelf ? (data.library?.shelf || []).filter(a => (a.artist_id || a.artist) === (v.id || v.name)) : v.albums;
  if (v.error) return empty(v.error);
  if (!list) return empty("Loading…");
  if (!list.length) return empty("No albums");
  return [...list].sort((a, b) => (b.year || 0) - (a.year || 0)).map(a => albumRow(a, { sub: a.year ? String(a.year) : "" })).join("");
}

// An album's page: its cover, name and artist (a tap opens the artist), Play and Add to queue, then its tracks
function album(v) {
  const a = { ...albums.get(v.uri), ...v.album };
  const on = data.playing?.album_uri === v.uri ? data.playing.track_uri : "";
  const shelfMark = (data.library?.shelf || []).some(s => s.uri === v.uri);
  const head = `<div class="dk-album">${art(v.uri, "dk-big")}<div class="dk-ainfo">
      <b>${esc(a.name || "")}</b>
      ${a.artist ? `<button class="dk-link" data-artist="${esc(a.artist_id || "")}" data-name="${esc(a.artist)}"${a.artist_id ? "" : ' data-shelf="1"'}>${esc(a.artist)}</button>` : ""}
      <span>${esc([a.year, shelfMark && "On your shelf", data.library?.heard?.[v.uri]].filter(Boolean).join(" · "))}</span>
      ${a.reason ? `<em>${esc(a.reason)}</em>` : ""}
      <div class="dk-abtn"><button class="pill main" data-play-album="${esc(v.uri)}">${glyph("play")}<span>Play</span></button>
        <button class="pill" data-queue-album="${esc(v.uri)}">${glyph("list-plus")}<span>Add to queue</span></button></div></div></div>`;
  if (v.error) return head + empty(v.error);
  if (!v.tracks) return head + empty("Loading…");
  return head + v.tracks.map((t, i) => trackRow(t, v.uri, { n: i + 1, sub: t.artist !== a.artist ? t.artist : "", playing: t.uri === on })).join("");
}

export const PAGES = { shelf, curated, radio, history, search, queue, artist, album };

// The page's title and the line under it
export function heading(v) {
  if (v.kind === "artist") return [v.name, v.shelf ? "On your shelf" : "On Spotify"];
  if (v.kind === "album") return [(albums.get(v.uri) || v.album)?.name || "Album", ""];
  const lib = data.library;
  if (v.kind === "curated") return ["Curated", lib?.curated?.albums?.length ? `${lib.curated.albums.length} albums picked for you this week` : ""];
  if (v.kind === "radio") return ["Radio", "A radio for each genre, your favourites first"];
  if (v.kind === "history") return ["History", "What you have played in the last 30 days"];
  if (v.kind === "queue") return ["Queue", data.playing?.queue?.length ? "Plays next, after the current track" : ""];
  if (v.kind === "search") return ["Search", ""];
  return ["Shelf", lib ? `${lib.shelf.length} albums` : ""];
}

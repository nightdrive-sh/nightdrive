// The home's low cards for Sessions, Inbox, Notes, Recorder, Podcasts, Studio, Reader, Maps and Forge (home.js, #4282; cards of their own since #4189): the app's name
// and one short state, a tap opens it. Sessions dims with the computer off (off.js, #4071); Inbox (#4075) and Notes
// work from the app's own copy then, so theirs don't. Inbox and Notes open over the whole screen (inbox.js, notes.js),
// Desktop the app's own view over the page.
import { esc, sessionsKnown, store } from "./api.js";
import { lowHtml, put } from "./tile.js";
import { openInbox } from "./inbox.js";
import { data as inbox, onInbox } from "./inboxdata.js";
import { data as notes, onNotes } from "./notedata.js";
import { openNotes } from "./notes.js";
import "./ask.js";       // not first loaded by askfab.js, after home.js: at a popstate its drawer is asked first whose step it was (#5960)
import { data as studio, onStudio, openStudio, load as loadStudio } from "./studio.js";
import { openReader } from "./reader.js";
import { cardLine as forgeLine, openForge } from "./forge.js";
import { openRecorder } from "./recorder.js";
import { bridge as recorderBridge, data as recorder, live as recording, length as recLength, onRecorder, load as loadRecorder } from "./recorderdata.js";
import { openPodcasts } from "./podcasts.js";
import { bridge as podcastsBridge, data as podcasts, live as podcast, onPodcasts, load as loadPodcasts } from "./podcastsdata.js";
import { data as reader, FeedOrder, lead, newCount, onReader } from "./readerdata.js";
import { openMaps } from "./maps.js";
import { data as maps, onMaps } from "./mapsdata.js";
import { mapsFace, mapsTap, notesFace, podcastsFace, podcastsFrame, podcastsTap, podcastsTick, readerFace } from "./tilefaces.js";
import { returning } from "./returnto.js";

// What needs you: one that asks you something (a PM's too), or one that finished while you were away, not done with ✅
// and not a PM (a project manager waits for you most of the time: it would always count). app.js's title counts it too.
export function needCount(list) {
  return list.filter(s => s.state === "permission" || s.asks || (s.wants && !s.done && !s.pm)).length;
}

function sessionsState() {
  const list = store.state?.sessions || [];
  if (!list.length && !sessionsKnown(store.state)) return "";
  const need = needCount(list), work = list.filter(s => s.state === "working").length;
  const parts = [];
  if (need) parts.push(`<span class="need"><i></i>${need} need${need === 1 ? "s" : ""} you</span>`);
  if (work) parts.push(`<span>${work} working</span>`);
  if (!parts.length) parts.push(`<span>${list.length ? `${list.length} session${list.length === 1 ? "" : "s"}` : "No sessions"}</span>`);
  return parts.join('<span class="sep">·</span>');
}

// From the Inbox's own look (inboxdata.js: the app's copy, or the computer), else the state's count
function inboxState() {
  const n = inbox.loaded ? inbox.unread : store.state?.cached ? null : store.state?.inbox?.unread;
  if (n == null) return "";
  return n ? `<span class="due"><b>${n}</b> unread</span>` : "<span>All read</span>";
}

function notesState() {
  if (!notes.loaded) return "";
  const n = notes.notes.length;
  return `<span>${n ? `${n} note${n === 1 ? "" : "s"}` : "No notes yet"}</span>`;
}

function studioState() {
  if (!studio.loaded || studio.error) return "";
  const n = studio.songs.length;
  return `<span>${n ? `${n} song${n === 1 ? "" : "s"}` : "No songs yet"}</span>`;
}

// Recorder (#5511): the recording under way and its time, else how many are on their way, else how many there are
function recorderState() {
  if (recording.state !== "idle") {
    return `<span class="due"><b>${recording.state === "paused" ? "Paused" : "Recording"}</b> ${recLength(recording.seconds)}</span>`;
  }
  if (!recorder.loaded || recorder.error && !recorder.recordings.length) return "";
  const busy = recorder.recordings.filter(r => r.state === "waiting" || r.state === "sent" || r.state === "transcribing").length;
  if (busy) return `<span>${busy} on the way</span>`;
  const n = recorder.recordings.length;
  return `<span>${n ? `${n} recording${n === 1 ? "" : "s"}` : "Record an idea"}</span>`;
}

// Podcasts (#5741): what plays here, else how many new episodes there are
function podcastsState() {
  if (!podcasts.loaded || podcasts.error && !podcasts.podcasts.length) return "";
  if (podcast.playing && podcasts.now?.id === podcast.id) return `<span class="due"><b>Playing</b></span><span class="sep">·</span><span class="rd-lead">${esc(podcasts.now.title)}</span>`;
  const n = podcasts.new.length;
  return `<span${n ? ' class="due"' : ""}>${n ? `<b>${n}</b> new` : podcasts.podcasts.length ? "Nothing new" : "Find a podcast"}</span>`;
}

// Reader (#5420): New's unread count and its most important story's headline, as the window's front page leads with it
function readerState() {
  if (!reader.loaded || reader.error) return "";
  const n = newCount(), top = lead();
  if (!n) return "<span>All read</span>";
  return `<span class="due"><b>${n}</b> new</span>${top ? `<span class="sep">·</span><span class="rd-lead">${esc(top.title)}</span>` : ""}`;
}

// app: the view its tap opens; open: it opens over the page instead (Inbox, Notes)
const card = (id, ic, name, state, more) => ({
  id, name, icon: ic, size: "low", app: id, html: () => lowHtml(ic, name), render: el => put(el, ".tile-state", state()), ...more,
});

export const sessions = card("sessions", "terminal", "Sessions", sessionsState, { computer: true });
export const inboxCard = card("inbox", "inbox", "Inbox", inboxState, { open: openInbox, on: [onInbox] });
export const notesCard = card("notes", "note", "Notes", notesState, { open: openNotes, on: [onNotes], face: notesFace,
  status: () => notes.loaded ? { empty: "No notes yet" } : { failed: notes.error }, keeps: () => true });
// Studio's songs (#5328), Reader's card after it: on the computer (its Hub folder), so dimmed with it off; only with the plugin
export const studioCard = card("studio", "keyboard-music", "Studio", studioState, {
  computer: true, plugin: "studio", open: openStudio, on: [onStudio],
});
if (store.state?.plugins?.includes("studio") || !store.state) loadStudio();
// Recorder (#5511): only with the plugin on the computer. In the iOS app it records with the computer off too (its own
// recorder, the recording waits for the Hub or the computer), so it dims only in a browser. The app's sign is the sound
// wave: the microphone is Dictate's, beside it (#6025)
export const recorderCard = card("recorder", "audio-lines", "Recorder", recorderState, {
  computer: !recorderBridge, plugin: "recorder", open: openRecorder, on: [onRecorder],
});
if (store.state?.plugins?.includes("recorder") || !store.state) loadRecorder();
// Podcasts (#5741): only with the plugin on the computer. The iOS app has its own copy and plays the episodes itself, so
// it dims only in a browser
export const podcastsCard = card("podcasts", "podcast", "Podcasts", podcastsState, {
  computer: !podcastsBridge, plugin: "podcasts", open: openPodcasts, on: [onPodcasts],
  // (not kept while it plays: opened anew it doesn't)
  status: () => !podcasts.loaded ? {} : podcasts.error && !podcasts.podcasts.length ? { failed: true }
    : { empty: podcasts.podcasts.length ? "Nothing new" : "Find a podcast" }, keeps: () => !podcast.playing, frame: podcastsFrame,
  face: podcastsFace, tick: podcastsTick, tap: podcastsTap,
});
if (store.state?.plugins?.includes("podcasts") || !store.state) loadPodcasts();
// Reader's stories (#5420): on the computer, so dimmed with it off; only with the plugin, and the desktop's files
// shared (readerdata.js FeedOrder: not in a copy of Companion without them). reader.js looks for the card's numbers
export const readerCard = card("reader", "bookmark", "Reader", readerState, {
  computer: true, plugin: "reader", when: () => !!FeedOrder, open: openReader, on: [onReader], face: readerFace,
  status: () => !reader.loaded ? {} : reader.error ? { failed: true } : { empty: "All read" }, keeps: () => true,
});
// Maps (#6020): only with the plugin on the computer. The map and the search are the map services' own and the places kept here, so
// it doesn't dim with the computer off
const mapsState = () => { const n = maps.places.length; return maps.loaded ? `<span>${n ? `${n} place${n === 1 ? "" : "s"}` : "Find a place"}</span>` : ""; };
// Over the page's own Reload (returnto.js): the view alone, as the place looked at or for isn't kept
returning("maps", { on: s => !!s.maps, now: () => document.querySelector("body > .detail.maps:not(.leaving)") && {}, open: () => openMaps() });
export const mapsCard = card("maps", "map", "Maps", mapsState, { plugin: "maps", open: () => openMaps(), on: [onMaps], face: mapsFace, tap: mapsTap,
  status: () => maps.loaded ? { empty: "Find a place" } : { failed: store.failed && !store.online }, oneLine: true });
// Forge's print (#5499): only while there is one (the state's `forge`: printing, done on the bed or waiting for its
// time, forgeview.py shown), first of the low cards after Now playing, its percent and time left live; it opens the
// print's page (forge.js). On the computer, so dimmed with it off
export const forgeCard = card("forge", "box", "Forge", () => `<span>${esc(forgeLine(store.state?.forge))}</span>`, {
  computer: true, plugin: "forge", when: () => !!store.state?.forge, open: openForge,
});
// The computer's screen (#4363): the iOS app's own view (RoyalVNC), from bridge 5 on; a browser has no such view, so
// no card there. It needs the computer on, as Sessions does.
const desktopState = () => `<span>${store.state?.cached ? "" : "View your computer's screen"}</span>`;
export const desktopCard = card("desktop", "monitor", "Desktop", desktopState, {
  computer: true, when: () => !!window.nightdrive?.desktop, open: () => window.nightdrive.desktop(),
});

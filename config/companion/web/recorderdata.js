// Recorder's data on the page (#5511, protocol.md › Recorder): the recordings (/api/recorder: in the iOS app its own
// with the computers' transcripts, in a browser the computer's), and the app's recorder as it records, through the
// bridge's `window.nightdrive.recorder` (bridge 6: start, pause, resume, save, look; its state comes back as the
// "nightdrive-recorder" event). A browser has no recorder: the view lists and reads, and has no Record.
import { get, toast } from "./api.js";
import { clock } from "./region.js";

export const bridge = window.nightdrive?.version >= 6 ? window.nightdrive.recorder || null : null;
export const data = { loaded: false, recordings: [], error: "" };
// The recorder's state: idle | recording | paused, its seconds so far, its level (0–1), its name; error once
export const live = { state: "idle", seconds: 0, level: 0, name: "", error: "" };
const listeners = [];
export function onRecorder(fn) { listeners.push(fn); }
const tell = () => { for (const fn of listeners) fn(); };

export async function load() {
  try {
    const got = await get("/api/recorder");
    data.recordings = got.recordings || [];
    data.error = "";
  } catch {
    data.error = data.loaded ? data.error : "The computer didn't answer";
  }
  data.loaded = true;
  tell();
}

// One recording with its whole transcript, or null
export async function one(name) {
  try {
    return await get("/api/recorder/" + encodeURIComponent(name));
  } catch {
    return null;
  }
}

// Something still to come: a recording not yet sent, not yet taken in, or being transcribed (the list asks sooner)
export const pending = () => data.recordings.some(r => r.state === "waiting" || r.state === "sent" || r.state === "transcribing");

if (bridge) {
  addEventListener("nightdrive-recorder", e => {
    const was = live.state;
    Object.assign(live, { level: 0, error: "" }, e.detail || {});
    if (live.error) toast(live.error, true);      // the microphone not allowed, the demo, a save that failed
    tell();
    if (was !== "idle" && live.state === "idle") load();     // saved: it is in the list now
  });
  bridge.look();
}

// "2:34", "1:02:09"
export function length(s) {
  if (typeof s !== "number" || !isFinite(s)) return "";
  const t = Math.max(0, Math.floor(s)), h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60;
  const ss = String(t % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

// "13:31" today, "Yesterday", "Thu" this week, else "19 Nov" (as the Notes list and Studio)
export function when(epoch) {
  if (!epoch) return "";
  const t = new Date(epoch * 1000), today = new Date();
  today.setHours(0, 0, 0, 0);
  const day = 864e5;
  if (t >= today) return clock(t);
  if (t >= today - day) return "Yesterday";
  if (t >= today - 6 * day) return t.toLocaleDateString("en-GB", { weekday: "short" });
  const opts = { day: "numeric", month: "short" };
  if (t.getFullYear() !== today.getFullYear()) opts.year = "numeric";
  return t.toLocaleDateString("en-GB", opts);
}

// What a recording's row says of where it is
export const STATES = {
  waiting: "Waiting to send", sent: "Sent, waiting for a computer", transcribing: "Transcribing",
  done: "", recorded: "No transcript",
};

// A transcript's paragraphs, "[mm:ss] text" each (Recorder's transcribe.py): [{at (seconds or null), mark, text}]
export function paragraphs(text) {
  return (text || "").split(/\n\s*\n/).map(p => p.trim()).filter(Boolean).map(p => {
    const m = p.match(/^\[(\d+):(\d\d)(?::(\d\d))?\]\s*/);
    if (!m) return { at: null, mark: "", text: p };
    const at = m[3] ? (+m[1] * 3600 + +m[2] * 60 + +m[3]) : (+m[1] * 60 + +m[2]);
    return { at, mark: m[0].trim().slice(1, -1), text: p.slice(m[0].length) };
  });
}

// Hold to talk, with Apple's speech recognition (the same as the keyboard's dictation): hold a button and talk, let go
// and the words go to done(). The panel's big button (dictate.js) and the box's (compose.js) both use it. In Nightdrive's
// iOS app it is the app's own (window.nightdrive, protocol.md › The app), which keeps working where the web view's
// falters; elsewhere the browser's. Where there is none, the callers fall back to writing.
import { toast } from "./api.js";

export const Recognition =
  window.nightdrive?.SpeechRecognition || window.SpeechRecognition || window.webkitSpeechRecognition;
const LAST_WORDS_MS = 400;     // the recognizer still hears this long after you let go: the last words
const FINAL_WAIT_MS = 1500;    // then stop(): its final result comes before its end, which this caps
const TAP_MS = 350;            // a press shorter than this, with no words, is a tap (tapped(), when given)

// The language it listens for: the device's own (one saved as companion.lang wins, for a later choice)
export function lang() {
  try { return localStorage.getItem("companion.lang") || navigator.language || "fi-FI"; } catch { return navigator.language || "fi-FI"; }
}

// heard(words) as they come, started() when it listens, done(words) once when it stops ("" when nothing was heard);
// tapped(), when given, for a short press with no words instead of done("") (the tile's Answer: a tap opens its box)
// after: it listens only once held this many ms, for a button that is mostly tapped (askfab.js): no microphone, nor its
// permission's question, for a tap; when(): whether it listens at all now
export function holdToTalk(button, { heard = () => {}, started = () => {}, done, tapped = null, after = 0, when = () => true }) {
  let soon = null, rec = null, words = "", downAt = 0, upAt = 0, stopping = null;
  const finish = () => {
    const r = rec;
    if (!r) return;
    rec = null;
    clearTimeout(stopping);
    stopping = null;
    // A result that comes later no longer changes the words shown, as they are no longer the words sent
    r.onresult = r.onerror = r.onend = null;
    button.classList.remove("on");
    try { r.abort(); } catch {}
    const said = words;
    words = "";            // given once, however many ways the listening ends
    // a tap: let go (upAt), quickly; not the recognizer ending by itself while the button is still held
    if (!said && tapped && upAt && upAt - downAt < TAP_MS) tapped(); else done(said);
  };
  // Let go: it hears the last words a moment longer, then stops, and the words are taken at its end, once its final
  // result is in. Taken at stop() instead, they were often the first half: the app's web view gives "Tes" until the
  // final "Testaan" (Dashboard #3183).
  const release = () => {
    if (!rec || stopping) return;
    stopping = setTimeout(() => {
      try { rec?.stop(); } catch { finish(); return; }
      stopping = setTimeout(finish, FINAL_WAIT_MS);
    }, LAST_WORDS_MS);
  };
  const listen = () => {
    words = "";
    rec = new Recognition();
    rec.lang = lang();
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = e => {
      words = Array.from(e.results, r => r[0].transcript).join(" ").replace(/\s+/g, " ").trim();
      heard(words);
    };
    rec.onerror = e => { if (e.error !== "aborted" && e.error !== "no-speech") toast(`Dictation: ${e.error}`, true); };
    rec.onend = () => finish();
    try { rec.start(); } catch { rec = null; return; }
    button.classList.add("on");
    started();
  };
  button.addEventListener("pointerdown", e => {
    e.preventDefault();
    downAt = Date.now(); upAt = 0;
    if (rec || !when()) return;
    // a mouse let go beside the button ends it too, as a finger does
    try { button.setPointerCapture(e.pointerId); } catch { /* gone already */ }
    clearTimeout(soon);
    if (after) soon = setTimeout(listen, after); else listen();
  });
  button.addEventListener("pointerup", () => {
    clearTimeout(soon);
    upAt = Date.now();
    if (rec) release();
    else if (tapped && upAt - downAt < TAP_MS) tapped();     // it couldn't listen (no microphone): a tap still taps
  });
  button.addEventListener("pointercancel", () => { clearTimeout(soon); release(); });
  button.addEventListener("contextmenu", e => e.preventDefault());
}

// The microphone inside a message field (writerow.js, #4990): dictation into the field, with Apple's speech recognition
// as every Answer has it (speech.js: the iOS app's own, else the browser's). A tap starts it and the words come into
// the field as they are heard, to read over before Send; a second tap (the button lit meanwhile) stops it. Held, it is
// the Answer button it took the place of: talk, let go and the words go at once (send()). The keyboard's own
// dictation is still there beside it.
import { toast } from "./api.js";
import { lang, Recognition } from "./speech.js";

const HOLD_MS = 600;           // pressed this long, it is held: let go and it is sent
const LAST_WORDS_MS = 400;     // the recognizer still hears this long after you let go (speech.js's)
const FINAL_WAIT_MS = 1500;    // then stop(): its final result comes before its end, which this caps
const GONE_MS = 500;           // how often a listening checks its button is still on the page

export const canDictate = !!Recognition;

// button: the field's microphone; area: its textarea. put(words) shows the words (the field's own text before the
// listening, then what is heard); send() sends what the field holds; changed(on) as it starts and stops.
// Returns { listening(), stop() }: stop() ends it where it is, the words kept (typing in the field does it)
export function fieldMic(button, area, { put, send, changed = () => {} }) {
  let rec = null, before = "", downAt = 0, held = false, ending = null, watch = null;
  const words = list => Array.from(list, r => r[0].transcript).join(" ").replace(/\s+/g, " ").trim();

  // over: the recognizer is done (its end, or aborted); thenSend: a held press let go
  const over = (thenSend = false) => {
    const r = rec;
    if (!r) return;
    rec = null;
    clearTimeout(ending);
    ending = null;
    clearInterval(watch);
    r.onresult = r.onerror = r.onend = null;
    try { r.abort(); } catch {}
    button.classList.remove("on");
    changed(false);
    if (thenSend && area.value.trim()) send();
  };
  const listen = () => {
    before = area.value.trim();
    rec = new Recognition();
    rec.lang = lang();
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = e => {
      const w = words(e.results);
      put(before && w ? `${before} ${w}` : before || w);
    };
    rec.onerror = e => { if (e.error !== "aborted" && e.error !== "no-speech") toast(`Dictation: ${e.error}`, true); };
    rec.onend = () => over(held);
    try { rec.start(); } catch { rec = null; return; }
    button.classList.add("on");
    changed(true);
    // A tap listens until told: its view closed, or the row hidden (Away off, the computer gone), nothing could
    // tell it, and the microphone stayed open into a field no one sees (#4990's review)
    watch = setInterval(() => { if (button.isConnected === false || button.offsetParent === null) over(false); }, GONE_MS);
  };
  // It hears the last words a moment longer, then stops, and its final result comes before its end (speech.js)
  const finish = thenSend => {
    if (!rec || ending) return;
    held = thenSend;
    ending = setTimeout(() => {
      const r = rec;
      try { r?.stop(); } catch { over(thenSend); return; }
      // its end may have come inside stop(): no cap then, or it would end a later listening
      if (rec === r) ending = setTimeout(() => over(thenSend), FINAL_WAIT_MS);
    }, LAST_WORDS_MS);
  };

  // Pressed, the button would take the focus and the keyboard would drop (or come up): the field keeps what it has
  button.addEventListener("pointerdown", e => {
    e.preventDefault();
    try { button.setPointerCapture(e.pointerId); } catch {}     // a mouse let go beside the button ends it too
    downAt = Date.now();
    if (rec) return finish(false);     // the second tap: stop, the words stay to send
    held = false;
    listen();
  });
  button.addEventListener("pointerup", () => {
    if (rec && !ending && Date.now() - downAt >= HOLD_MS) finish(true);
  });
  button.addEventListener("pointercancel", () => { if (rec && Date.now() - downAt >= HOLD_MS) finish(false); });
  button.addEventListener("contextmenu", e => e.preventDefault());

  return { listening: () => !!rec, stop: () => over(false) };
}

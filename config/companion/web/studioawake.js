// The screen stays on while Studio's Control shows a song (#5731): the hands are on the MIDI keyboard, and iOS counts only
// touches. In the app its own bridge does it (bridge 7, protocol.md › The app), elsewhere the browser's Wake Lock.
// Not for a computer that is gone or a closed Studio: a page left open for the night lets the screen sleep.
const GRACE_MS = 60000;         // a dropped connection that is back within this never lets go
let on = false;                 // whether the screen should stay on now
let lock = null;                // the browser's, held
let asking = false;
let letting = 0;                // the timer that lets go

const app = window.nightdrive?.awake;

// playable: there is a song to turn
export function awake(playable) {
  if (playable) {
    clearTimeout(letting);
    letting = 0;
    if (!on) { on = true; app ? app(true) : ask(); }
  } else if (on && !letting) letting = setTimeout(rest, GRACE_MS);
}
// At once: the page closes
export function rest() {
  clearTimeout(letting);
  letting = 0;
  if (!on) return;
  on = false;
  if (app) return app(false);
  lock?.release().catch(() => {});
  lock = null;
}

// Refused (Low Power Mode, or Safari wanting a touch first), it is asked again with the next touch
async function ask() {
  if (!on || lock || asking || !navigator.wakeLock || document.visibilityState !== "visible") return;
  asking = true;
  const got = await navigator.wakeLock.request("screen").catch(() => null);
  asking = false;
  if (!got) return;
  if (!on) return got.release().catch(() => {});      // closed meanwhile
  lock = got;
  // The browser lets go by itself as the page is hidden
  got.addEventListener("release", () => { if (lock === got) lock = null; });
  if (got.released) lock = null;
}
if (!app) {
  document.addEventListener("visibilitychange", ask);
  addEventListener("pointerup", ask, { capture: true, passive: true });
}

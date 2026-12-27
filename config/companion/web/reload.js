// "New version available › Reload" (newversion.js): the page's files on the computer are newer than this page's.
// In a browser a reload brings them. In Nightdrive's iOS app the page is its copy's (nightdrive://, protocol.md › The
// app's copy), and an app before bridge 4 (build 112) brings the computer's new files into the copy only when it opens
// or comes back to the front, not on a reload: the reload showed the same old page and the offer again, for good
// (#4214). So there, while the copy is still older than the computer's, the page opens from the computer itself, which
// the app keeps in its window as the same computer's; the copy catches up the next time the app is in front, and the
// next open is the copy's again. From bridge 4 the app brings the new files before it serves a reload.
// Where the page was goes along (returnto.js, #6129): kept in this page's storage, or in the address of the computer's own.
import { appInfo, inApp } from "./off.js";
import { inAddress, place, stow } from "./returnto.js";

// The computer's own address, from the copy's origin (nightdrive://<host>-<port>/, the app's Machine.appURL)
export function computerURL(origin = location) {
  const m = /^(.+)-(\d+)$/.exec(origin.hostname || "");
  if (!m) return null;
  const [, host, port] = m;
  // Companion is HTTPS on the tailnet (tailscale serve); only a demo on this machine's loopback is plain HTTP
  const scheme = host === "127.0.0.1" || host === "localhost" ? "http" : "https";
  return `${scheme}://${host}${port === "443" ? "" : `:${port}`}/`;
}

// web: the computer's version (the state's `web`)
export async function goReload(web) {
  // the home's step alone is left behind it, so no Back leads to a page of before the reload
  let kept = null;
  try { kept = await place(); } catch (e) { console.warn("The page's place:", e); }     // the new version all the same, at the home
  if (inApp && (window.nightdrive?.version || 0) < 4 && web) {
    const copy = (await appInfo())?.web;
    const there = copy !== web && computerURL();
    // replace: the app's back gesture doesn't lead to the old page
    if (there) return location.replace(there + (kept ? inAddress(kept) : ""));
  }
  if (kept) stow(kept);
  location.reload();
}

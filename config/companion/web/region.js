// Web kit: Regional (config/companion/kit/README.md)
// Settings › Region's clock on the page (#4340): every time Companion writes ("13:00", "1:00 PM") is the desktop's
// way, as the kit's Regional.time writes it, not the phone's or browser's locale. The pattern is the state's
// region.time (lib/regional.py, from regions.json: H HH h hh mm AP); kept with the state (off.js), so a page opened
// with the computer off writes the same. Pure but for the pattern held here, so todaytile_test.py runs it in node.

const ISO = "HH:mm";            // before the state says, or from a server without it: Regional's own fallback
let pattern = ISO;

const pad = n => String(n).padStart(2, "0");

// The state's region ({ name, time }), or anything else for the fallback
export function setRegion(region) {
  pattern = typeof region?.time === "string" && region.time ? region.time : ISO;
}

// A Date's time in the region's way: "13:00", "9:05", "1:00 PM"
export function clock(d) {
  const h = d.getHours(), m = d.getMinutes();
  return pattern.replace(/HH|H|hh|h|mm|AP/g, t =>
    t === "HH" ? pad(h) : t === "H" ? String(h) : t === "hh" ? pad(h % 12 || 12) : t === "h" ? String(h % 12 || 12)
      : t === "mm" ? pad(m) : h < 12 ? "AM" : "PM");
}

// The region writes AM and PM: a time column needs the room for "10:00 AM"
export const twelveHour = () => pattern.includes("AP");

// A "14:30" (a due's time, a local "YYYY-MM-DDTHH:MM"'s end) in the region's way; what isn't a time as it is
export function hhmm(text) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(text || "");
  return m ? clock(new Date(2000, 0, 1, +m[1], +m[2])) : text || "";
}

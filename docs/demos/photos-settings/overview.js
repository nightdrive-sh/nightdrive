// Way d's first page: how all of it stands in one large line, how much is where in large numbers, and the same as bars, the cloud's
// and this computer's on one scale. Only what `photos cloud status` and `photos icloud status` know already
"use strict";
const LATE = 3;                 // GB that wait to be uploaded, while the cloud is full
function overviewD() {
  const c = S.cloud, a = S.apple, full = c === "error", on = c === "room", here = on ? S.set : HERE, there = full ? HERE - LATE : HERE;
  // The worst first; another one shows in its own number's tone
  const st = full ? { ...CLOUD.error, end: details() } : a === "again" ? { ...APPLE.again, end: appleEnd() } : c === "reading" ? CLOUD.reading : a === "fetching" ? APPLE.fetching
    : { icon: "cloud-check", title: "Up to date", note: `Uploaded today at 14:32, and ${c === "first" ? "not read back whole yet" : "all of it read back on 12.12.2026"}` };
  const big = (page, icon, tone, name, n, unit, text) => `<button class="big-n ${tone}" data-act="sub:${page}"><span>${Desk.icon(icon, 15)}${name}</span><b>${n}<small>${unit}</small></b><p>${text}</p></button>`;
  const bar = (name, total, ...parts) => `<div class="place"><span>${name}</span><div class="bar">${parts.map(([k, gb]) => gb > 0 ? `<i class="${k}" style="width:${gb / HERE * 100}%"></i>` : "").join("")}</div><em>${total} GB</em></div>`;
  const key = (k, t) => `<span><i class="${k}"></i>${t}</span>`;
  return hero(st, st.end || "")
    + `<div class="numbers">${big("icloud", "cloud-download", a === "again" ? "warn" : "", "From iCloud", a === "out" ? "Off" : a === "fetching" ? "128" : a === "choose" ? "0" : "37", a === "out" ? "" : "photos", { out: "Not signed in", choose: "Pick what comes", again: "New ones wait there", fetching: "640 MB so far" }[a] || "12 of them today")}`
    + big("cloud", "cloud", full ? "bad" : "", "In the cloud", there, "GB", full ? "214 to upload" : `${FILES} files`)
    + big("room", "hard-drive", "", "On this computer", here, "GB", on ? `At most ${S.set} GB` : "All originals") + "</div>"
    + heading("What is where") + `<div class="places">${bar("Cloud", there, ["fixed", FIXED], ["stay", there - FIXED], ["late", HERE - there])}${bar("Here", here, ["fixed", FIXED], ["stay", here - FIXED], ["go", HERE - here])}</div>`
    + `<div class="key">${key("fixed", "Videos and raw files")}${key("stay", "Photos")}${on ? key("go", "Only in the cloud") : ""}${full ? key("late", "To upload") : ""}</div>`;
}

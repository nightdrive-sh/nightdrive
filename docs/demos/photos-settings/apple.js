// The sign-in to iCloud (ICloudSignIn.qml) and what comes from it (ICloudChoice.qml), the same in every way.
// The code is one field drawn as six boxes, so a paste fills them all and ⌫ goes from box to box
"use strict";
function signIn() {
  const g = S.sign, code = S.apple === "code", off = g.busy ? "disabled" : "";
  const back = button(code ? "Back" : "Cancel", "signBack", "esc", { kind: "quiet" });
  const body = code
    ? `<p class="lead">${g.sms ? `Apple sent a code as a text message to ${PHONE}.` : "Apple shows a code on your devices. Allow the sign-in there, then type the code here."}</p>
       <div class="code ${off} ${g.wrong ? "wrong" : ""}">${[0, 1, 2, 3, 4, 5].map(i => `<i class="${i === Math.min(5, g.digits.length) && !g.busy ? "at" : ""}">${g.digits[i] || ""}</i>`).join("")}<input id="code" value="${g.digits}" inputmode="numeric" autocomplete="off" maxlength="6" ${off}></div>
       ${g.wrong ? note(g.wrong, "bad") : ""}
       <div class="others"><span>No code?</span>${button(g.busy === "sms" ? "Asking Apple…" : `Text ${PHONE}`, "sms", "", { kind: "quiet", busy: g.busy === "sms", off: g.busy })}${button(g.busy === "show" ? "Asking Apple…" : g.sms ? "Show It on My Devices" : "Show It Again", "show", "", { kind: "quiet", busy: g.busy === "show", off: g.busy })}</div>`
    : `<label>Apple account<input id="account" value="${ACCOUNT}" ${off}></label><label>Password<input id="password" type="password" value="${g.busy ? "••••••••" : ""}" ${off}></label>
       ${said("Your password is sent only to Apple and is not saved. This computer stays signed in. Sign out before you give it to someone else.")}`;
  return `<h3>${code ? "The code from Apple" : "Sign in to iCloud"}</h3>${body}<div class="answers">${back}${button(g.busy === "next" ? "Waiting for Apple…" : code ? "Continue" : "Sign In", "signNext", "enter", { kind: "strong", busy: g.busy === "next", off: g.busy || code && g.digits.length < 6 })}</div>`;
}
// Nothing is picked ready: with today in the day's field, what was in iCloud before was left out unseen
const COMES = [["all", "All photos", "Also from the Shared Library. This can take days."],
               ["day", "Photos since a date", "Photos added to iCloud on that day or later."],
               ["new", "Only new photos", "Photos already in iCloud are not downloaded."]];
const FOUND = { all: "18 204 photos to download (96 GB). 3 120 are already on this computer. You have 640 GB of free space.", day: "37 photos to download (212 MB). You have 640 GB of free space." };
function choice() {
  const p = S.pick;
  const answer = !p ? "" : p === "new" ? button("Start", "start", "enter", { kind: "strong" })
    : S.looking ? button("Counting Photos…", "none", "", { busy: true }) + button("Stop", "unlook", "", { kind: "quiet" })
    : S.found ? button("Start Download", "start", "enter", { kind: "strong", icon: "cloud-download" }) : button("Count Photos", "look", "enter", { kind: "strong", off: p === "day" && !S.day });
  return `<div class="group choices">${COMES.map(([k, t, d]) => `<div class="row opens ${p === k ? "on" : ""}" data-act="pick:${k}"><div class="line"><i class="radio"></i><div class="words"><b>${t}</b><p>${d}</p></div>${k === "day" && p === "day" ? `<input id="day" type="date" value="${S.day}">` : ""}</div></div>`).join("")}</div>`
    + (S.found && p !== "new" ? `<p class="lead">${FOUND[p]}</p>` : "") + `<div class="answers left">${answer}${S.changing ? button("Cancel", "keep", "b", { kind: "quiet" }) : ""}${p ? "" : said("Choose one to continue.")}</div>`;
}
const SINCE = () => ({ all: "All photos", day: `Photos added since ${S.day.split("-").reverse().map(Number).join(".")}`, new: "Only new photos" }[S.picked]);

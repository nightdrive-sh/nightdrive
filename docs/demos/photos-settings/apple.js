// The sign-in to iCloud (ICloudSignIn.qml) and what comes from it (ICloudChoice.qml), the same in every way.
// The code is one field drawn as six boxes, so a paste fills them all and ⌫ goes from box to box
"use strict";
function signIn() {
  const g = S.sign, code = S.apple === "code", off = g.busy ? "disabled" : "";
  const back = button(code ? "Back" : "Cancel", "signBack", "esc", { kind: "quiet" });
  const body = code
    ? `<p class="lead">${g.sms ? `Apple sent a code as a text message to ${PHONE}.` : "Apple shows a code on your devices. Allow the sign-in there, and write the code here."}</p>
       <div class="code ${off} ${g.wrong ? "wrong" : ""}">${[0, 1, 2, 3, 4, 5].map(i => `<i class="${i === Math.min(5, g.digits.length) && !g.busy ? "at" : ""}">${g.digits[i] || ""}</i>`).join("")}<input id="code" value="${g.digits}" inputmode="numeric" autocomplete="off" maxlength="6" ${off}></div>
       ${g.wrong ? note(g.wrong, "bad") : ""}
       <div class="others"><span>No code?</span>${button(g.busy === "sms" ? "Asking Apple…" : `Text ${PHONE}`, "sms", "", { kind: "quiet", busy: g.busy === "sms", off: g.busy })}${button(g.busy === "show" ? "Asking Apple…" : g.sms ? "Show It on My Devices" : "Show It Again", "show", "", { kind: "quiet", busy: g.busy === "show", off: g.busy })}</div>`
    : `<label>Apple account<input id="account" value="${ACCOUNT}" ${off}></label><label>Password<input id="password" type="password" value="${g.busy ? "••••••••" : ""}" ${off}></label>
       ${said("The password goes to Apple only, and isn’t saved. What stays here is a session that opens your iCloud data: sign out if you give the computer away.")}`;
  return `<h3>${code ? "The code from Apple" : "Sign in to iCloud"}</h3>${body}<div class="answers">${back}${button(g.busy === "next" ? "Waiting for Apple…" : code ? "Continue" : "Sign In", "signNext", "enter", { kind: "strong", busy: g.busy === "next", off: g.busy || code && g.digits.length < 6 })}</div>`;
}
// Nothing is picked ready: with today in the day's field, what was in iCloud before was left out unseen
const COMES = [["all", "Everything in iCloud", "Your library and the Shared Library, at full size. It may take days."],
               ["day", "From a day on", "Photos added to iCloud since that day."],
               ["new", "Only new ones from now on", "What is in iCloud already doesn’t come."]];
const FOUND = { all: "18 204 photos would come, 96 GB. 3 120 are here already. This disk has 640 GB free.", day: "37 photos would come, 212 MB. This disk has 640 GB free." };
function choice() {
  const p = S.pick;
  const answer = !p ? "" : p === "new" ? button("Start from Now On", "start", "enter", { kind: "strong" })
    : S.looking ? button("Looking Through iCloud…", "none", "", { busy: true }) + button("Stop", "unlook", "", { kind: "quiet" })
    : S.found ? button("Start Fetching", "start", "enter", { kind: "strong", icon: "cloud-download" }) : button("See What Would Come", "look", "enter", { kind: "strong", off: p === "day" && !S.day });
  return `<div class="group choices">${COMES.map(([k, t, d]) => `<div class="row opens ${p === k ? "on" : ""}" data-act="pick:${k}"><div class="line"><i class="radio"></i><div class="words"><b>${t}</b><p>${d}</p></div>${k === "day" && p === "day" ? `<input id="day" type="date" value="${S.day}">` : ""}</div></div>`).join("")}</div>`
    + (S.found && p !== "new" ? `<p class="lead">${FOUND[p]}</p>` : "") + `<div class="answers left">${answer}${S.changing ? button("Keep as It Was", "keep", "b", { kind: "quiet" }) : ""}${p ? "" : said("Pick one to go on.")}</div>`;
}
const SINCE = () => ({ all: "Everything in iCloud", day: `Photos added since ${S.day.split("-").reverse().map(Number).join(".")}`, new: "Photos added since today" }[S.picked]);

// The window as it was on 29.12.2026, to compare with
"use strict";
(() => {
  const check = (on, text, key, act, off) => `<button class="check ${off ? "off" : ""}" ${off ? "disabled" : `data-act="${act}" data-cap="${key}"`}><i>${on ? Desk.icon("check", 11) : ""}</i>${text}${cap(key)}</button>`;
  const big = (...a) => button(...a).replace('class="btn', 'class="btn big');
  const stack = (...x) => `<div class="stack">${x.join("")}</div>`;
  WAYS.now = { name: "Now", about: "The window as it was on 29.12.2026. The sign-in and the choice of what comes are the new ones here too.", draw: () => {
    const c = S.cloud, a = S.apple, st = S.page === "cloud" ? CLOUD[c] : APPLE[a], first = c === "first";
    const head = `<h3>Settings</h3><div class="line plain tabs">${segments(TABS, S.page, "page")}<kbd>←</kbd><kbd>→</kbd></div>`, foot = big("Close", "close", "esc", { icon: "x" });
    if (S.page === "cloud") return head + `<div class="line plain"><div class="words"><b class="mono">storagebox:Library</b><p>${st.title}  ·  ${c === "error" ? "214 to upload" : c === "reading" ? "31 870 to go" : FILES + " files"}</p></div>${details()}</div>`
      + stack(check(S.auto, "Send new photos by themselves", "s", "auto"), said("Looked for every 15 minutes, whether Photos is open or not. They wait while the network is metered, as a phone’s is."))
      + stack(check(c === "room", "Make room on this computer", "r", "room", c !== "ok" && c !== "room"), said("When the originals here take more than the limit, the oldest are removed from this computer and are only in the cloud. They stay on the timeline, and opening one gets it back."),
        c === "ok" || c === "room" ? "" : `<div class="note info">${Desk.icon("info", 13)}<span>Before it can be on, the whole cloud has to be read back once.</span></div>`, first ? big("Read the Cloud Back", "read", "c", { icon: "cloud-check" }) : "",
        `<label class="short"><span>Limit <small>GB of originals here</small> ${cap("l")}</span><input value="100"></label>`, said(`Videos and raw files (${FIXED} GB) always stay here, and are more than the limit alone.`)) + foot;
    if (a === "out") return head + said("New photos from your iPhone come to this computer by themselves, without a Mac: to iCloud in your photos, by year and month. Your own library and the Shared Library come, shared albums and hidden photos don’t.") + said("iCloud is only read. Nothing there is changed or deleted, and what you delete here doesn’t come again.") + said("On the iPhone, Settings › your name › iCloud › Access iCloud Data on the Web has to be on. With Advanced Data Protection it hasn’t been tried.") + big("Sign In to iCloud…", "signOpen", "i", { kind: "strong", icon: "log-in" }) + foot;
    if (a === "choose" || S.changing) return head + choice() + foot;
    return head + stack(`<b>${ACCOUNT}</b>`, said(st.title), a === "again" ? note(st.note) + big("Sign In Again…", "signOpen", "i", { kind: "strong", icon: "log-in" }) : said(st.note), progress(st.part)) + stack(check(S.appleAuto, "Fetch new photos by themselves", "s", "appleAuto"), said("Looked for once an hour, whether Photos is open or not. They wait while the network is metered, as a phone’s is."))
      + said("What comes: " + SINCE().toLowerCase()) + `<div class="answers left">${a === "fetching" ? big("Stop", "fetchStop", "u") : a === "on" ? big("Fetch Now", "fetch", "u", { icon: "cloud-download" }) + big("Change What Comes…", "change", "c", { kind: "quiet" }) : ""}${big("Sign Out…", "signOut", "x", { kind: "quiet", icon: "log-out" })}</div>` + foot;
  } };
})();

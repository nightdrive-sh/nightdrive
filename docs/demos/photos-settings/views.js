// The three ways. Each gives the card's insides for the page that shows
"use strict";
const TABS = [["cloud", "Photos Cloud"], ["icloud", "From iCloud"]];
const top_ = under => `<header><h3>Settings</h3><button class="x" data-act="close" title="Close (esc)">${Desk.icon("x", 16)}</button></header>${under}`;
const details = () => button("Details", "details", "d");
const appleEnd = kind => ({ out: button("Sign In…", "signOpen", "i", { kind: "strong" }), again: button("Sign In…", "signOpen", "i", { kind: "strong" }), fetching: button("Stop", "fetchStop", "u", { kind }), on: button("Fetch Now", "fetch", "u", { kind }) }[S.apple] || "");
const PHONE_FIRST = "On the iPhone first: Settings › your name › iCloud › Access iCloud Data on the Web. Photos only reads iCloud: nothing there is changed or deleted.";
const account = () => row({ title: ACCOUNT, note: "Your Apple account", end: button("Sign Out…", "signOut", "x") });

function cloudRows(room = true) {
  return group(row({ ...CLOUD[S.cloud], end: details() }), row({ title: "Upload new photos by themselves", note: "Every 15 minutes, but not over a phone’s network", end: toggle(S.auto, "auto", "s") })) + (room ? group(roomRows()) : "");
}
function appleRows() {
  const a = S.apple, st = row({ ...APPLE[a], end: appleEnd() });
  if (a === "out") return group(st) + said(PHONE_FIRST);
  if (a === "choose" || S.changing) return (S.changing ? "" : group(st)) + heading("What comes") + choice() + (S.changing ? "" : group(account()));
  return group(st, row({ title: "Fetch new photos by themselves", note: "Once an hour, but not over a phone’s network", end: toggle(S.appleAuto, "appleAuto", "s") }),
               row({ title: "What comes", note: SINCE(), end: button("Change", "change", "c", { off: a !== "on" }) })) + group(account());
}
const hero = (st, end) => `<div class="hero ${st.tone || ""}">${Desk.icon(st.icon, 34)}<div><b>${st.title}</b><p>${st.note}</p>${progress(st.part)}<div class="acts">${end}</div></div></div>`;
const plain = (title, text, end) => `<div class="line plain"><div class="words"><b>${title}</b><p>${text}</p></div>${end}</div>`;

const WAYS = {
  a: { name: "A  Rows", about: "Rows in groups, as in Nightdrive’s own Settings. What it is stands at the left, and what changes it at the right of the same row, always in the same place.",
       good: "Nothing to look for: one column of words, one of buttons. Both pages are built alike, and it is what Settings and Calendar already do.", bad: "How it stands isn’t larger than the rest.",
       draw: () => top_(segments(TABS, S.page, "page")) + (S.page === "cloud" ? cloudRows() : appleRows()) },
  b: { name: "B  Status and steps", about: "How it stands comes first and large, with its button under it. Making room is three steps in their order, and the next one has the coloured button.",
       good: "Says best what has to be done before making room, and why it can’t be on yet.", bad: "The longest. The steps are needed once, and after that they are only one row.",
       draw: () => top_(segments(TABS, S.page, "page")) + (S.page === "cloud"
         ? hero(CLOUD[S.cloud], details()) + heading("New photos") + plain("Upload them by themselves", "Every 15 minutes, but not over a phone’s network", toggle(S.auto, "auto", "s")) + heading("Room on this computer") + roomSteps()
         : hero(APPLE[S.apple], S.apple === "choose" ? "" : appleEnd()) + (S.apple === "out" ? said(PHONE_FIRST) : S.apple === "choose" || S.changing ? heading("What comes") + choice()
           : heading("New photos") + plain("Fetch them by themselves", "Once an hour, but not over a phone’s network", toggle(S.appleAuto, "appleAuto", "s")) + plain("What comes", SINCE(), button("Change", "change", "c", { off: S.apple !== "on" })))
           + (S.apple === "out" ? "" : heading("Account") + plain(ACCOUNT, "Your Apple account", button("Sign Out…", "signOut", "x")))) },
  c: { name: "C  One page", about: "No tabs. The first page says how all of it stands, in the order photos go: from iCloud, to the cloud, off this computer. A row opens its own page, and Esc comes back.",
       good: "All of it at a glance, and something wrong shows whichever page it is on. Each page is short.", bad: "One more click to every setting, and the keys (s, r, c…) work only on a row’s own page.",
       draw: () => {
         const arrow = Desk.icon("chevron-right", 16), c = S.cloud;
         if (!S.sub) return top_("") + group(row({ ...APPLE[S.apple], title: "From iCloud", note: S.apple === "out" ? "Not signed in" : `${APPLE[S.apple].title}`, end: arrow, act: "sub:icloud" }),
           row({ ...CLOUD[c], title: "Photos Cloud", note: `${CLOUD[c].title}  ·  ${c === "error" ? "214 to upload" : c === "reading" ? "31 870 files to go" : FILES + " files"}`, end: arrow, act: "sub:cloud" }),
           row({ icon: "hard-drive", title: "Room on this computer", note: c === "room" ? `At most ${S.set} GB of originals here` : c === "ok" ? `Off  ·  ${HERE} GB of originals here` : c === "reading" ? "Can be made once the cloud has been read back" : "Can’t be made yet", end: arrow, act: "sub:room" }));
         return `<header><button class="x back" data-act="sub:" title="Back (esc)">${Desk.icon("arrow-left", 17)}</button><h3>${{ icloud: "From iCloud", cloud: "Photos Cloud", room: "Room on this computer" }[S.sub]}</h3><button class="x" data-act="close">${Desk.icon("x", 16)}</button></header>`
           + (S.sub === "icloud" ? appleRows() : S.sub === "cloud" ? cloudRows(false) : group(roomRows()));
       } },
};

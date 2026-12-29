// Making room on this computer. The limit is asked as it is turned on or changed, never before it can be, and what it would mean is
// drawn: a limit under what always stays (videos and raw files) can't be met, and that is said before anything is on
"use strict";
function roomQuestion() {
  const l = S.limit, stay = Math.max(0, Math.min(HERE, l) - FIXED), go = Math.max(0, HERE - FIXED - stay), pct = n => n / HERE * 100 + "%", low = l < FIXED;
  return `<div class="question"><div class="ask"><span>Use at most</span><div class="stepper"><input id="limit" value="${l}" inputmode="numeric"><button data-act="less">${Desk.icon("minus", 13)}</button><button data-act="more">${Desk.icon("plus", 13)}</button></div><span>GB on this computer</span></div>
    <div class="bar"><i class="fixed" style="width:${pct(FIXED)}"></i><i class="stay" style="width:${pct(stay)}"></i><i class="go" style="width:${pct(go)}"></i></div>
    <dl><dt class="fixed"></dt><dd>Videos and raw files (always stay here)</dd><dd>${FIXED} GB</dd><dt class="stay"></dt><dd>${low ? "Photos that stay here" : "Newest photos (stay here)"}</dd><dd>${stay} GB</dd><dt class="go"></dt><dd>${low ? "All photos" : "Oldest photos"} (only in the cloud)</dd><dd>${go} GB</dd></dl>
    ${low ? note(`${l} GB is too little. Videos and raw files always stay here, and they take ${FIXED} GB. All your photos would be only in the cloud.`) : go ? "" : said("Nothing is removed now. Your photos already fit.")}
    ${said("Photos that are only in the cloud still show here, and are downloaded when you open them. Keep another backup too: the cloud has the only full copy of them.")}
    <div class="answers">${button("Cancel", "roomNo", "esc", { kind: "quiet" })}${button(S.cloud === "room" ? "Save" : "Free Up Space", "roomYes", "enter", { kind: "strong" })}</div></div>`;
}
const ROOM = "Keep the oldest photos only in the cloud. They still show in Photos.";
// Ways a and c: one row, whose right end is what can be done now
function roomRows() {
  if (S.cloud === "first") return row({ glyph: "hard-drive", title: "Free up space", note: `${ROOM} Before this, Photos must check that every file in the cloud is OK. It can take hours.`, end: button("Check the Cloud", "read", "c") });
  if (S.cloud === "reading") return row({ glyph: "hard-drive", title: "Free up space", note: "You can turn this on when the check is done.", end: '<span class="value">34 %</span>' });
  if (S.cloud === "error") return row({ glyph: "hard-drive", title: "Free up space", note: "You can turn this on when everything is in the cloud.", end: '<span class="value">Not yet</span>' });
  const on = S.cloud === "room";
  return row({ glyph: "hard-drive", title: "Free up space", note: ROOM, end: toggle(on, "room", "r"), below: S.asking && !on ? roomQuestion() : "" })
    + (on ? row({ glyph: "sliders-horizontal", title: `Use at most ${S.set} GB`, note: `Videos and raw files (${FIXED} GB) always stay on this computer`, end: S.asking ? "" : button("Change", "ask", "l"), below: S.asking ? roomQuestion() : "" }) : "");
}
// Way b: what has to be done, in its order
function roomSteps() {
  const c = S.cloud, on = c === "room", read = c === "ok" || on, sent = c !== "error";
  const step = (n, done, now, title, text, end, below) => `<li class="${done ? "done" : now ? "now" : ""}"><em>${done ? Desk.icon("check", 13) : n}</em><div><div class="line"><div class="words"><b>${title}</b>${text ? `<p>${text}</p>` : ""}</div>${end || ""}</div>${below || ""}</div></li>`;
  if (on && !S.asking) return `<div class="line plain"><div class="words"><b>Use at most ${S.set} GB</b><p>Videos and raw files (${FIXED} GB) always stay on this computer</p></div>${button("Change", "ask", "l")}${button("Turn Off", "room", "r", { kind: "quiet" })}</div>`;
  return said(ROOM) + `<ol>${step(1, sent, !sent, "Upload everything", sent ? "" : "214 files left, but the cloud is full")}`
    + step(2, read, sent && !read, "Check the cloud", read ? "" : c === "reading" ? "31 870 files left" : "Makes sure every file is OK. It can take hours.", c === "first" ? button("Check the Cloud", "read", "c", { kind: "strong" }) : "", c === "reading" ? progress(34) : "")
    + step(3, false, read, "Choose how much space to use", "", read && !S.asking ? button("Choose…", "room", "r", { kind: "strong" }) : "", S.asking ? roomQuestion() : "") + "</ol>";
}

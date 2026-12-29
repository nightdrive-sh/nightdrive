// Making room on this computer. The limit is asked as it is turned on or changed, never before it can be, and what it would mean is
// drawn: a limit under what always stays (videos and raw files) can't be met, and that is said before anything is on
"use strict";
function roomQuestion() {
  const l = S.limit, stay = Math.max(0, Math.min(HERE, l) - FIXED), go = Math.max(0, HERE - FIXED - stay), pct = n => n / HERE * 100 + "%", low = l < FIXED;
  return `<div class="question"><div class="ask"><span>Keep at most</span><div class="stepper"><input id="limit" value="${l}" inputmode="numeric"><button data-act="less">${Desk.icon("minus", 13)}</button><button data-act="more">${Desk.icon("plus", 13)}</button></div><span>GB of originals here</span></div>
    <div class="bar"><i class="fixed" style="width:${pct(FIXED)}"></i><i class="stay" style="width:${pct(stay)}"></i><i class="go" style="width:${pct(go)}"></i></div>
    <dl><dt class="fixed"></dt><dd>Videos and raw files, which always stay</dd><dd>${FIXED} GB</dd><dt class="stay"></dt><dd>${low ? "Photos" : "The newest photos"}</dd><dd>${stay} GB</dd><dt class="go"></dt><dd>${low ? "All photos" : "The oldest photos"}, then only in the cloud</dd><dd>${go} GB</dd></dl>
    ${low ? note(`${l} GB can’t be reached: videos and raw files alone take ${FIXED} GB. Every photo’s original would leave this computer.`) : go ? "" : said("Nothing leaves yet: the originals here fit in it.")}
    ${said("They stay on the timeline, and opening one gets it back. The cloud has their only copy, so keep another one somewhere else too.")}
    <div class="answers">${button("Cancel", "roomNo", "esc", { kind: "quiet" })}${button(S.cloud === "room" ? "Set the Limit" : "Make Room", "roomYes", "enter", { kind: "strong" })}</div></div>`;
}
const ROOM = "The oldest originals leave this computer and open from the cloud.";
// Ways a and c: one row, whose right end is what can be done now
function roomRows() {
  if (S.cloud === "first") return row({ glyph: "hard-drive", title: "Make room on this computer", note: `${ROOM} First the whole cloud is read back once, to be sure of every file.`, end: button("Read It Back", "read", "c") });
  if (S.cloud === "reading") return row({ glyph: "hard-drive", title: "Make room on this computer", note: "It can be turned on once the cloud has been read back.", end: '<span class="value">34 %</span>' });
  if (S.cloud === "error") return row({ glyph: "hard-drive", title: "Make room on this computer", note: "It can be turned on once everything is in the cloud.", end: '<span class="value">Not yet</span>' });
  const on = S.cloud === "room";
  return row({ glyph: "hard-drive", title: "Make room on this computer", note: ROOM, end: toggle(on, "room", "r"), below: S.asking && !on ? roomQuestion() : "" })
    + (on ? row({ glyph: "sliders-horizontal", title: `At most ${S.set} GB here`, note: `${HERE} GB now, ${FIXED} GB of it videos and raw files that always stay`, end: S.asking ? "" : button("Change", "ask", "l"), below: S.asking ? roomQuestion() : "" }) : "");
}
// Way b: what has to be done, in its order
function roomSteps() {
  const c = S.cloud, on = c === "room", read = c === "ok" || on, sent = c !== "error";
  const step = (n, done, now, title, text, end, below) => `<li class="${done ? "done" : now ? "now" : ""}"><em>${done ? Desk.icon("check", 13) : n}</em><div><div class="line"><div class="words"><b>${title}</b>${text ? `<p>${text}</p>` : ""}</div>${end || ""}</div>${below || ""}</div></li>`;
  if (on && !S.asking) return `<div class="line plain"><div class="words"><b>At most ${S.set} GB of originals here</b><p>${HERE} GB now, ${FIXED} GB of it videos and raw files that always stay</p></div>${button("Change", "ask", "l")}${button("Turn Off", "room", "r", { kind: "quiet" })}</div>`;
  return said(ROOM) + `<ol>${step(1, sent, !sent, "Everything is in the cloud", sent ? "" : "214 to upload, but the cloud is full")}`
    + step(2, read, sent && !read, "The cloud is read back once", read ? "" : c === "reading" ? "31 870 files to go" : "To be sure of every file", c === "first" ? button("Read It Back", "read", "c", { kind: "strong" }) : "", c === "reading" ? progress(34) : "")
    + step(3, false, read, "Choose how much stays here", "", read && !S.asking ? button("Choose…", "room", "r", { kind: "strong" }) : "", S.asking ? roomQuestion() : "") + "</ol>";
}

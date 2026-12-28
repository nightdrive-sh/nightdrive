// A message's buttons on the page (#3331, #4075): those its sender named, as the window's ActionButtons.qml has them,
// and the sender's own session. What acts on the device works anywhere: an address opens in the device's browser, a
// task (its own, a task button's, the one made from it) in the page's Tasks view. What acts on the computer (open a
// file, run, a session, try, land: press.py's LOCAL) is pressed there (POST …/press): dimmed while the computer is off
// (off.js) or when the message was left on another computer, where it works; a tap on a dimmed one says why.
// A run button asks first on a card with its whole command and folder, as the window does; land shows its commits.
import { esc, sheet, store, toast } from "./api.js";
import { busyPill } from "./busypill.js";
import { glyph } from "./glyph.js";
import { commandLine, elsewhere, LOCAL, press } from "./inboxdata.js";
import { acting, begin, drop, working } from "./taskbusy.js";
import { hold, letGo } from "./viewcover.js";

const GLYPHS = { open: "folder-open", url: "external-link", run: "square-terminal", session: "bot", task: "list-checks",
                 try: "flask-conical", land: "git-merge" };

const computer = () => store.state?.host || "The computer";
const machineOff = () => document.body.classList.contains("machine-off");

// A Land pressed here (#6199): on its way it says so (busypill.js), and landed it stays so, as the message was read
// before that. Read again, the computer's own word counts (unlanded since, more to land); the app's copy has none. Drawn in its place, the message around it as it is
const landedHere = new Map();       // the button's key → { base: the branch it landed in, seen: the button then }
const keyOf = (msg, which) => `${msg.id}/${which}`;
function paint(msg) {
  const box = [...document.querySelectorAll(".ibuttons")].find(b => b.dataset.msg === msg.id);
  if (box) box.outerHTML = buttonsHTML(msg);
}

// The buttons, [{kind, label, which, …}]: its actions by their place (press's N), then its sender's session
function buttons(msg) {
  // seen: the button as show gave it, sent with the press so the computer refuses one that is another by now (#4815)
  const out = (Array.isArray(msg.actions) ? msg.actions : []).map((a, i) => {
    const here = landedHere.get(keyOf(msg, String(i)));
    return { ...a, which: String(i), seen: a, ...(here && (here.seen === a || !a.state) ? { state: { state: "landed", base: here.base } } : {}) };
  });
  const s = msg.from || {};
  if (s.kind === "claude" && s.session && !out.some(a => a.kind === "session" && a.session === s.session)) {
    out.push({ kind: "session", label: "Session", which: "session" });
  }
  // its task and the one made from it, as the window's chips: opened in the page's Tasks
  for (const n of [msg.task, msg.made]) {
    if (n && !out.some(a => a.kind === "task" && Number(a.task) === Number(n))) out.push({ kind: "task", label: `#${n}`, task: n });
  }
  return out;
}

const landed = a => (a.kind === "land" || a.kind === "try") && a.state?.state === "landed";

// Why it can't be pressed now, or ""
function blocked(msg, a) {
  if (!LOCAL.includes(a.kind)) return "";
  if (elsewhere(msg)) return `Works on ${elsewhere(msg)}, where it was left`;
  if (machineOff()) return `${computer()} is off`;
  return "";
}

export function buttonsHTML(msg) {
  const list = buttons(msg);
  if (!list.length) return "";
  return `<div class="ibuttons" data-msg="${esc(msg.id)}">${list.map((a, i) => {
    const doing = a.kind === "land" && ["look", "land"].find(w => acting(keyOf(msg, a.which), w));
    if (doing) return busyPill(acting(keyOf(msg, a.which), doing), doing, "ibtn");
    const why = blocked(msg, a);
    const label = landed(a) && a.kind === "land" ? `Landed in ${a.state.base || "its branch"}` : a.label || a.kind;
    const tip = why || (a.kind === "url" ? a.url : a.kind === "open" ? a.path : a.kind === "run" ? `Run: ${commandLine(a)}` : "");
    // dimmed while the computer is off by inbox.css (body.machine-off), so it follows the computer without a redraw
    const dim = (elsewhere(msg) && LOCAL.includes(a.kind)) || landed(a) ? " dim" : LOCAL.includes(a.kind) ? " local" : "";
    // An address is a link of its own: opened by the browser, so it works with the computer off and in the app
    return a.kind === "url" && /^https?:\/\//.test(a.url || "")
      ? `<a class="pill ibtn" href="${esc(a.url)}" target="_blank" rel="noopener" title="${esc(tip)}">${glyph(GLYPHS.url)}<span>${esc(label)}</span></a>`
      : `<button class="pill ibtn${dim}" data-btn="${i}" title="${esc(tip)}">${glyph(landed(a) && a.kind === "land" ? "check" : GLYPHS[a.kind] || "circle")}<span>${esc(label)}</span></button>`;
  }).join("")}</div>`;
}

// A task opened in the page's Tasks view (tasks.js takes the event), the Inbox closed first: it is over the page
export async function openTask(n, close) {
  hold();        // it stays in sight till Tasks has slid in over it (viewcover.js)
  await close();
  const ev = new CustomEvent("nightdrive:open-task", { detail: { number: Number(n) }, cancelable: true });
  if (window.dispatchEvent(ev)) { letGo(); toast(`#${n} is in Tasks`); }
}

// A tap in the message: true when it was a button's. close: the Inbox view's own (a promise), for a task
export function buttonClick(e, msg, close) {
  const b = e.target.closest("button[data-btn]");
  if (!b) return false;
  const a = buttons(msg)[Number(b.dataset.btn)];
  if (!a) return true;
  const why = blocked(msg, a);
  if (why) { toast(why, true); return true; }
  if (a.kind === "task") openTask(a.task, close);
  else if (a.kind === "run") confirmRun(msg, a);
  else if (a.kind === "land") land(msg, a);
  else go(msg, a);
  return true;
}

async function go(msg, a, extra = {}) {
  let done;
  const key = keyOf(msg, a.which), act = a.kind === "land" ? begin(key, "land") : null;
  if (act) paint(msg);
  try {
    done = await press(msg.id, { which: a.which, ...(a.seen ? { seen: a.seen } : {}), ...extra });
  } catch (e) {
    return toast(e.status === 503 ? `${computer()} isn't on` : e.message, true);
  } finally {
    if (act) {
      if (done?.landed || done?.already) landedHere.set(key, { base: done.base || "its branch", seen: a.seen });
      drop(key, "land", act);
      paint(msg);
    }
  }
  if (act && !done.landed && !done.already) return toast(done.reason || "It didn't land", true);
  if (done.choose) return pick(msg, a, done.choose);       // try: one of several things, its card asks which
  toast(done.tried ? `${done.open ? "Open already" : "Opened"} on ${computer()}: ${done.tried}`
    : done.ran ? `Running on ${computer()}: ${a.label}`
    : done.landed ? `Landed in ${done.base}` : done.already ? `Landed in ${done.base} already`
    : `${a.label}: on ${computer()}'s screen`);
}

// The whole command and its folder first, as the window's RunPanel: it runs only from this card's Run
async function confirmRun(msg, a) {
  const s = sheet(`<div class="row"><span class="sec">${esc(a.label)}</span></div>
    <div class="ask-text">Runs on ${esc(computer())}, in ${esc(a.dir || "?")}:</div>
    <pre class="icmd">${esc(commandLine(a))}</pre>
    <div class="row"><span class="spacer"></span><button class="pill no">Cancel</button>
      <button class="pill main yes">Run</button></div>`, { cls: "small" });
  s.el.querySelector(".no").onclick = s.close;
  s.el.querySelector(".yes").onclick = () => { s.close(); go(msg, a, { yes: true }); };
}

// What lands, as it is now (press without yes answers with it), then yes
async function land(msg, a) {
  const key = keyOf(msg, a.which);
  if (working(key)) return;
  const act = begin(key, "look");
  paint(msg);
  let st;
  try {
    st = await press(msg.id, { which: a.which, ...(a.seen ? { seen: a.seen } : {}) });
  } catch (e) {
    return toast(e.status === 503 ? `${computer()} isn't on` : e.message, true);
  } finally {
    if (st?.already) landedHere.set(key, { base: st.base || "its branch", seen: a.seen });
    drop(key, "look", act);
    paint(msg);
  }
  if (!st.ask) return toast(st.already ? `Landed in ${st.base} already` : `${a.label}: done`);
  const commits = (st.commits || []).map(c => typeof c === "string" ? c : c.subject || "").filter(Boolean);
  const s = sheet(`<div class="row"><span class="sec">Land #${esc(a.task)}?</span></div>
    <div class="ask-text">${commits.length} commit${commits.length === 1 ? "" : "s"} into ${esc(st.base || "its branch")}${
      st.checkout ? ` (${esc(st.checkout)})` : ""}</div>
    ${commits.length ? `<pre class="icmd">${esc(commits.join("\n"))}</pre>` : ""}
    <div class="row"><span class="spacer"></span><button class="pill no">Cancel</button>
      <button class="pill main yes">Land</button></div>`, { cls: "small" });
  s.el.querySelector(".no").onclick = s.close;
  s.el.querySelector(".yes").onclick = () => { s.close(); go(msg, a, { yes: true }); };
}

function pick(msg, a, targets) {
  const s = sheet(`<div class="row"><span class="sec">Try #${esc(a.task)}</span></div>
    ${targets.map((t, i) => `<button class="pill ipick" data-i="${i}"${t.ready === false ? " disabled" : ""}>${esc(t.label || t.id)}</button>`).join("")}
    <div class="row"><span class="spacer"></span><button class="pill no">Cancel</button></div>`, { cls: "small" });
  s.el.querySelector(".no").onclick = s.close;
  for (const b of s.el.querySelectorAll(".ipick")) {
    b.onclick = () => { s.close(); go(msg, a, { target: targets[Number(b.dataset.i)].id }); };
  }
}

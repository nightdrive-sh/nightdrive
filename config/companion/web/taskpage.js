// A task's own page in the Tasks view (#4199), in the list's place as the desktop window's TaskPage: back to the list
// (or the task it was opened from) and the buttons on a bar, then its title, its number, project, due, priority and
// type, what its session does and why it waits for you; under them the note and the tasks inside it (tasknote.js)
// beside Claude's conversation (taskthread.js). Wide, the two are columns; narrower, they take turns under a switch,
// as on the desktop. The title, the due and the note open their sheets (tasksheet.js); the type and the priority
// show, as the app's copy can't change them. Drawn again from the view's model with every look, the thread apart.
import { esc, post, store, timeout, toast } from "./api.js";
import { rewrite } from "./keepplace.js";
import { holds, selecting } from "./keepselection.js";
import { busyPill } from "./busypill.js";
import { glyph } from "./glyph.js";
import { acting, begin, drop, went, working } from "./taskbusy.js";
import { crossed, data, edit, old, tickStep } from "./taskdata.js";
import { Kinds, PlainLine, Status } from "./taskstatus.js";
import { numberChip, projectTag } from "./taskrow.js";
import { openDue, openEdit, openNote, openTitle } from "./tasksheet.js";
import { openAdd } from "./tasknew.js";
import { toggledBox } from "./notebox.js";
import { noteSide } from "./tasknote.js";
import { keptThread, threadView } from "./taskthread.js";
import { openDetail } from "./detail.js";
import { asksHere } from "./askcard.js";
import { refAt } from "./taskrefs.js";
import { linkMark } from "./viewhead.js";
import { keyboardPage } from "./keyboardpage.js";
import { dropPages, popPage, pushPage } from "./pageslide.js";
import { inFront } from "./front.js";

const ACT_MS = 130000;   // past the computer's own longest wait for a landing (taskruns.py task_act)
const WIDE_PX = 860;     // from this the note and the conversation are columns (the desktop's 980, less its margins)

// StatusMark.qml, as the rows' (taskrow.js); Working has none here, its line is the conversation's
const MARKS = { ready: "circle-check", land: "git-merge", plan: "list-checks",
                failed: "circle-alert", permission: "shield-alert", asking: "message-circle-question",
                replied: "message-circle", done: "circle-check", closed: "circle-dashed", stopped: "circle-stop",
                uncommitted: "git-commit-horizontal", waits: "hourglass", background: "hourglass" };
const TINT = { asking: "danger", permission: "caution", closed: "dim", failed: "danger", uncommitted: "caution", waits: "dim", background: "dim" };
const ROLES = { danger: "danger", primary: "primary", warning: "caution", faint: "dim" };

// box: the page's element; on: { back(), tick(task), finish(task): its Done, true once it went through, openNumber(n): a #N tapped, leave(): the page's step back in the
// history, step(): a page came or went, the history to follow (taskstep.js), away(): out to the view it was opened from
// (Today), true when it was } from tasks.js
export function taskPage(box, on) {
  box.innerHTML = `<div class="tp-bar"><button class="tp-back">${glyph("chevron-left")}<span></span></button>${linkMark()}
      <span class="spacer"></span><div class="tp-btns"></div></div>
    <div class="tp-cols">
      <div class="tp-left"><div class="tp-head"></div>
        <div class="tp-segs" role="tablist"><button data-pane="0">${glyph("notebook-text")}Note</button><button data-pane="1">${glyph("message-circle")}Claude<i class="tp-dot"></i></button></div>
        <div class="tp-side"></div></div>
      <div class="tp-right"></div>
    </div>`;
  const head = box.querySelector(".tp-head"), side = box.querySelector(".tp-side"), btns = box.querySelector(".tp-btns");
  const backLabel = box.querySelector(".tp-back span");
  // What scrolls: the columns as one where narrow, the left one where wide (taskpage.css). They are the same elements for
  // every task, and keep their scroll while the page is hidden: each opening sets it, or a task came up as far down as
  // the one before it was read (#5949)
  const scrollers = [box.querySelector(".tp-cols"), box.querySelector(".tp-left")];
  const place = () => scrollers.map(s => s.scrollTop);
  const scrollTo = (tops = [0, 0]) => scrollers.forEach((s, i) => { s.scrollTop = tops[i]; });
  const thread = threadView(box.querySelector(".tp-right"));
  let uid = "", stack = [], backTo = "", pane = 0, row = null, shown = { head: "", side: "", btns: "" };
  // What waits for this page to go back: under(), the page it lies over (a project manager's) in its place again however
  // this one closes; again(), after a step back alone (the session's view a #N was tapped in, tasks.js)
  let under = null, again = null;
  let visit = 0;               // counts the pages come and gone: whether the one a Done was tapped on still shows
  const finishing = new Set();  // the tasks whose Done is on its way
  let drawn = "", drawnSteps = [];      // the note and the steps as the page shows them: older than the task's while words are selected

  const fit = keyboardPage(box, { open: () => !!uid, pin: thread.pin });

  new ResizeObserver(() => box.classList.toggle("wide", box.clientWidth >= WIDE_PX)).observe(box);
  const setPane = p => {
    pane = p;
    box.dataset.pane = p;
    for (const b of box.querySelectorAll(".tp-segs [data-pane]")) b.classList.toggle("on", +b.dataset.pane === p);
  };
  setPane(0);

  function headHtml(t, st, m) {
    const list = m.lists.find(l => l.id === t.list_id);
    const dueTint = t.overdue ? "danger" : /^Today/.test(t.due_label || "") ? "primary" : t.due_label ? "dim" : "faint";
    const k = Kinds?.of(t.kind || "");
    const parts = [
      numberChip(t, true),
      list && list.name !== backTo ? projectTag(list) : "",
      t.due_label || !t.shownDone ? `<button class="tp-pick tp-due ${dueTint}">${esc(t.due_label || "Add a due")}${t.repeat && !t.shownDone ? " · " + esc(t.repeat_label || "repeats") : ""}</button>` : "",
      t.priority === "high" || t.priority === "low" ? `<span class="tp-pick ${t.priority === "high" ? "accent" : "dim"}">${t.priority === "high" ? "High priority" : "Low priority"}</span>` : "",
      k ? `<span class="tp-pick ${Kinds.tint(ROLES, t.kind)}">${glyph(k.icon)}${esc(k.label)}</span>` : "",
    ].filter(Boolean).join("");
    // Not Working: the conversation's last line says it, as on the desktop (#5765), and the switch's dot over the note
    const words = st.kind && st.kind !== "working" ? Status.labelWith(st) : "";
    const status = words ? `<span class="tp-status ${TINT[st.kind] || "primary"}">${glyph(MARKS[st.kind] || "circle")}<span>${esc(words)}</span>
      ${(st.kind === "asking" || st.kind === "permission") && sessionId(t) && (!box.classList.contains("wide") && pane === 0 || !asksHere(sessionOf(t)) || !thread.on()) ? `<button class="pill tint tp-answer">Answer</button>` : ""}</span>` : "";
    const waits = t.waiting && !t.shownDone ? `<div class="tp-waits"><b class="${t.waiting_by ? "tp-asks" : ""}"${t.waiting_by ? ` data-number="${t.waiting_by}"` : ""}>${t.waiting_by ? `Asks in #${t.waiting_by} →` : "Waits for you"}</b><span>${esc(PlainLine.line(t.waiting))}</span></div>` : "";
    // What Claude runs in the background, by name (BackgroundWork.qml, #6345)
    const works = t.shownDone ? "" : (st.background || []).map(w => `<div class="tp-work"><b>${w.agent ? "Agent" : "Command"}</b><span>${esc(w.text)}</span><i>${esc(Status.duration(w.at, Date.now()))}</i></div>`).join("");
    // the status on the number's line, as the desktop has it where it fits; a phone's line wraps it under
    return `<h1 class="tp-title">${esc(t.title)}</h1><div class="tp-meta">${parts}${status}</div>${waits}${works}`;
  }

  // The desktop page's bar, by what its state allows (TaskPage.qml): Stop while a turn runs; Edit (the title, due and
  // note); Later, as the notification's; Land in the project's word while its branch waits ("Land in dev"), strong
  // once the session has ended; Accept plan in Done's place while a plan is ready; Done, strong when Claude said it
  // is done, Open again once it is. Try stays on the computer. What only the computer does (Later, Land, Accept
  // plan) is dimmed while it is off: the app's copy can't. One that was pressed says how that goes (busypill.js) till
  // the new state is drawn, and the others that change the task are dimmed while it is on its way (#6199)
  function btnsHtml(t, st) {
    const at = what => acting(t.id, what), busy = working(t.id) || !!at("done");
    const dim = no => no ? " off" : "", off = dim(!thread.on() || busy), dis = off ? " disabled" : "";
    const b = (cls, g, label, more = "") => `<button class="pill ${cls}"${more} aria-label="${esc(label)}">${glyph(g)}<span>${esc(label)}</span></button>`;
    // The others stay in their places till its Done, shown at once elsewhere, has gone through
    const open = !t.shownDone && !at("undone") || !!at("done");
    const out = [];
    if (st.running && sessionId(t)) out.push(b("quiet tp-stop", "square", "Stop"));
    out.push(b("quiet tp-editall", "pencil", "Edit"));
    if (at("later")) out.push(busyPill(at("later"), "later", "quiet tp-later"));
    else if (open) out.push(b(`quiet tp-later${off}`, "alarm-clock", "Later", dis));
    if (at("land")) out.push(busyPill(at("land"), "land", "main tp-land"));
    else if (t.to_land > 0 && open)
      out.push(b(`${st.kind === "land" ? "main" : "quiet"} tp-land${off}`, "git-merge",
                 t.land_word || "Land", dis + ` title="${t.to_land} commit${t.to_land === 1 ? "" : "s"} to land; then it is Ready"`));
    const doing = ["done", "undone"].find(at);
    if (at("accept")) out.push(busyPill(at("accept"), "accept", "main tp-accept"));
    else if (doing) out.push(busyPill(at(doing), doing, "quiet tp-done"));
    else if (!t.shownDone && Status.planReady(t, st)) out.push(b(`main tp-accept${off}`, "list-checks", "Accept plan", dis));
    else out.push(b(`${st.kind === "ready" && !t.shownDone ? "main" : "quiet"} tp-done${dim(busy)}`, t.shownDone ? "rotate-ccw" : "check", t.shownDone ? "Open again" : "Done", busy ? " disabled" : ""));
    return out.join("");
  }

  // Land, Accept plan and Later through the computer (POST /api/tasks/N/land|accept|later): the toast says what came.
  // The new state is there once the branch waits no more (or another of the task's does), the plan doesn't, or the due
  // is Later's: another than before, or the answer's (it may be the same)
  const facts = { land: r => [r.to_land, r.land_word, r.land_at].join("|"), accept: r => String(r.plan_ready), later: r => r.due || "" };
  async function act(t, what) {
    if (!t.number || working(t.uid)) return;
    const now = () => { const r = on.model()?.rows.find(x => x.id === t.uid); return r ? facts[what](r) : ""; };
    const redraw = () => render(on.model()), was = now(), mine = begin(t.uid, what);
    redraw();
    try {
      const r = await fetch(`/api/tasks/${t.number}/${what}`, { method: "POST", body: "{}",
        headers: { "Content-Type": "application/json", "X-Companion": "1" }, signal: timeout(ACT_MS) })
        .catch(e => { throw new Error(e.name === "TimeoutError" ? "No answer from the computer" : "No connection to the computer"); });
      const got = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(got.error || `It didn't work (${r.status})`);
      crossed();
      if (what === "land" && !got.landed) drop(t.uid, what, mine); else went(t.uid, what, mine, redraw, () => now() !== was || (what === "later" && !!got.due && now() === got.due));
      toast(what === "accept" ? `Plan accepted: #${t.number}`
        : what === "later" ? `#${t.number} later: ${got.due_label || ""}`
        : got.landed ? `#${t.number} landed in ${got.base}: ${got.commits?.length || 0} commit${got.commits?.length === 1 ? "" : "s"}, ready for your Done`
        : got.reason || "It didn't land");
    } catch (e) {
      drop(t.uid, what, mine);
      toast(e.message, true);
    } finally {
      redraw();
      on.reload();
    }
  }

  // The run's id in the sessions' state (taskruns.py), for Answer and Stop: only while it is in it
  function sessionId(t) {
    const id = t.session ? "run-" + t.session : "";
    return id && (store.state?.sessions || []).some(s => s.id === id) ? id : "";
  }

  const sessionOf = t => (store.state?.sessions || []).find(s => s.id === sessionId(t)) || null;

  function render(m) {
    if (!uid || !m) return;
    row = m.rows.find(r => r.id === uid) || m.past.find(r => r.id === uid);
    if (!row) { close(); return on.step(); }
    const st = m.states[uid] || {};
    backLabel.textContent = stack.length ? "#" + (stack[stack.length - 1].number || "") : backTo;
    const h = headHtml(row, st, m), s = noteSide(row, m, !thread.on()), b = btnsHtml(row, st);
    if (h !== shown.head) rewrite(head, h);
    const wait = s !== shown.side && holds(side, () => render(on.model()));
    if (s !== shown.side && !wait) { rewrite(side, s); drawn = row.note || ""; drawnSteps = row.steps || []; }
    if (b !== shown.btns) rewrite(btns, b);
    shown = { head: h, side: wait ? shown.side : s, btns: b };
    box.classList.toggle("working", st.kind === "working");
    thread.show({ ...row, uid: row.id }, st, sessionOf(row));
  }

  // The page, and a task inside it, slide in over what was before as an iPhone app's pages; ← and the swipe back
  // slide them off again (pageslide.js, #5480)
  const main = () => box.closest(".af-main");

  // view: the picture of the session's view or Today it is opened from, for the swipe back (viewcover.js)
  function open(id, from, m, { over = null, then = null, view = null } = {}) {
    const go = () => {
      visit++;
      // back to it the note or the conversation shows where it was read (#6058)
      // (then: a #N of its own in a session's view over it, whose Back is that view again)
      if (uid && (id !== uid || then)) stack.push({ uid, number: row?.number, place: place(), pane, thread: thread.place(), again });
      else if (!uid) { stack = []; under = over; }
      if (id !== uid || then) again = then;
      if (!uid) backTo = from;
      uid = id;
      if (acting(id, "done")?.did) drop(id, "done");       // read already where it was pressed: here Open again
      shown = { head: "", side: "", btns: "" };
      setPane(0);
      box.closest(".tk-app").classList.add("paged");
      document.body.classList.add("tk-paged");
      scrollTo();       // once it shows: hidden, it takes none
      render(m);
    };
    if (id === uid && !then) { go(); return on.step(); }     // left open as Tasks was: its step went with the way home
    pushPage(main(), go, { back: on.leave, owner: box, view, pop: () => back(on.model()) });
    on.step();
  }

  function close() {
    visit++;
    dropPages(main(), box);     // its own alone: the list may be a page over Tasks' first, and the PM's isn't its
    uid = ""; stack = []; row = null;
    fit();
    const app = box.closest(".tk-app"), was = under;
    app.classList.remove("paged");
    document.body.classList.toggle("tk-paged", app.classList.contains("pmed"));
    under = again = null;
    was?.();
  }

  function back(m) {
    const prev = stack.pop();
    if (!prev && on.away?.()) return;
    const then = again;
    // The session's view it was opened from comes back under all of Tasks, which slides off it (home.js reveal, #6135)
    const until = then ? on.reveal(then) : null;
    if (!prev) return popPage(main(), () => { close(); on.back(); }, { until });
    popPage(main(), () => {
      visit++;
      uid = prev.uid;
      again = prev.again;
      shown = { head: "", side: "", btns: "" };
      setPane(prev.pane);
      render(m);
      scrollTo(prev.place);
      thread.back(prev.thread);
    }, { until });
  }

  // Over the page's own Reload (taskreturn.js): the pages open, the one that shows last; put there once each is open again
  const now = () => !uid ? null : { from: backTo, pages: [...stack, { uid, number: row?.number, place: place(), pane, thread: thread.place(), again }]
    .map(p => ({ uid: p.uid, number: p.number, place: p.place, pane: p.pane, thread: keptThread(p.thread), session: p.again?.session, over: p.again?.over })) };
  function put(pages) {
    const here = pages.at(-1);
    pages.slice(0, -1).forEach((p, i) => { if (stack[i]?.uid === p.uid) Object.assign(stack[i], { place: p.place, pane: p.pane, thread: p.thread }); });
    if (here.uid !== uid) return;
    setPane(here.pane);
    render(on.model());
    thread.back(here.thread);
  }

  // Done, once it went through, goes back as ← does (#6198, the desktop's finished()): to the list, or the task it was
  // opened from. Not on no to a question or an error, nor when the user went elsewhere meanwhile: back already, on
  // another page, in a sheet or in a view over this one. A second tap while it is on its way would open it again
  async function finish(t) {
    if (finishing.has(t.uid)) return;
    finishing.add(t.uid);
    const from = visit;
    try {
      if (!await on.finish(t)) return;
    } finally {
      finishing.delete(t.uid);
    }
    if (visit === from && box.checkVisibility() && history.state?.app === "tasks" && !history.state.lbox
        && !document.querySelector(".scrim")) on.leave();
  }

  const task = () => data.tasks.find(x => x.uid === uid) || old.find(x => x.uid === uid);
  box.addEventListener("click", async e => {
    const t = task();
    if (!t) return;
    const m = on.model();
    if (e.target.closest(".tp-back")) return on.leave();
    const p = e.target.closest(".tp-segs [data-pane]");
    if (p) { setPane(+p.dataset.pane); return render(m); }      // the head's Answer goes by the pane
    if (e.target.closest(".tp-title")) return selecting(e.target) ? null : openTitle(t);      // a word of it held, or dragged over: to copy
    if (e.target.closest(".tp-due")) return openDue(t);
    if (e.target.closest(".tp-edit, .tp-nonote")) return openNote(t);
    if (e.target.closest(".tp-addin")) return openAdd({ parent: t.uid, list: t.list });
    if (e.target.closest(".tp-done")) return t.done && !finishing.has(t.uid) ? on.tick(t) : finish(t);
    if (e.target.closest(".tp-editall")) return openEdit(t);
    for (const what of ["land", "accept", "later"]) if (e.target.closest(`.tp-${what}:not(.off)`)) return act(t, what);
    if (e.target.closest(".tp-answer")) return openDetail(sessionId(row));
    if (e.target.closest(".tp-stop")) return post(`/api/sessions/${encodeURIComponent(sessionId(row))}/stop`, {});
    const b = e.target.closest(".tp-box");
    if (b) {
      const note = drawn;      // the box's line is this one's; what changed since is merged in (note_base)
      return edit(t.uid, { note: toggledBox(note, +b.dataset.box), note_base: note }).catch(err => toast(err.message, true));
    }
    const s = e.target.closest(".tp-tick, .tp-words")?.closest(".tp-step:not(.off)");
    if (s) {
      if (selecting(s)) return;           // its words held or dragged over: to copy
      return tickStep(t.uid, drawnSteps[+s.dataset.step], +s.dataset.step, !s.classList.contains("on")).catch(err => toast(err.message, true));
    }
    const n = e.target.closest("[data-number]");
    if (n) {
      if (n.matches(".tp-ref") && !refAt(e)) return;       // selected over, not tapped
      const to = Number(n.dataset.number);
      return to === Number(t.number) ? null : on.openNumber(to);     // its own page is open already
    }
    const r = e.target.closest(".tk-row");
    const kid = r && data.tasks.find(x => x.uid === r.dataset.uid);
    if (!kid) return;
    if (e.target.closest(".tk-done, .tk-tick")) return on.tick(kid);
    open(kid.uid, backTo, m);
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && uid && !document.querySelector(".scrim") && !thread.typing()) on.leave();
  });

  // Its conversation, not the note alone (a phone shows one of them), and the computer's own lines, not the kept ones
  inFront(() => uid && row?.number && thread.on()
    ? { el: box, log: box.querySelector(".tt-log"),
        keys: ["task:" + row.number, ...(row.session ? ["session:run-" + row.session] : [])] } : null);

  return { open, close, render, now, put, isOpen: () => !!uid, uid: () => uid };
}

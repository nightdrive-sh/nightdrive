// A project's manager on its own page in the Tasks view (#4982), as the desktop window's PmPane: the robot in a
// project's head opens it in the list's place (as the pane does in a narrow window), ← goes back to the list. Its
// conversation and field are a task page's (taskthread.js) on the PM's source: `tasks pm show LIST` and `tasks pm say
// LIST` (GET /api/pm/LIST/thread, POST /api/pm/LIST/say), so a message here is the one written in the desktop's pane,
// and the first one starts the PM in the project's folder. What the PM does now is the sessions' state (its run
// "run-<session>"): Working and what it asks show over the field (taskthread.js, #5765), Stop in the bar while it works. A run's
// question comes as its row's question (sessions.py: a run's asks is always ""); while one question waits, a line
// written in the field is its answer, as PmPane.send does it, not a message kept for a later turn.
import { esc, post, store, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { threadView, PM } from "./taskthread.js";
import { openDetail } from "./detail.js";
import { asksHere } from "./askcard.js";
import { linkMark } from "./viewhead.js";
import { onViewport } from "./keyboard.js";
import { dropPages, popPage, pushPage } from "./pageslide.js";

// box: the page's element; on: { back() } from tasks.js
export function pmPage(box, on) {
  box.innerHTML = `<div class="tp-bar"><button class="tp-back">${glyph("chevron-left")}<span></span></button>${linkMark()}
      <span class="spacer"></span><div class="tp-btns"></div></div>
    <div class="tp-head pm-head"></div><div class="tp-right pm-thread"></div>`;
  const head = box.querySelector(".pm-head"), btns = box.querySelector(".tp-btns");
  const backLabel = box.querySelector(".tp-back span");
  let pm = null, shown = { head: "", btns: "" };       // pm: {uid, list, project, name, session}
  // Its name and session as `tasks pm show` last said: a first message gives it a session
  const thread = threadView(box.querySelector(".pm-thread"), { ...PM, got: g => {
    if (!pm || g.id && g.id !== pm.list) return;
    pm.name = g.name || pm.name;
    pm.session = g.session || "";
    render();
  }, answer: () => {
    const s = run(), q = s?.question;
    if (!q) return null;
    return async text => {
      if ((q.questions || []).length !== 1) {
        toast("It asks several things: answer them in the card above", true);
        return false;
      }
      const ok = await post(`/api/sessions/${encodeURIComponent(s.id)}/reply`,
                            { request: q.request, answers: { [q.questions[0].question]: text } });
      if (ok) toast("Answered");
      return ok;
    };
  } });

  // With the keyboard up, the page in the part of the screen that shows (taskpage.css .pm-kb), where it was across:
  // the thread's end and the field stay above the keyboard, the bar at the top. Also when iOS only moved the part that
  // shows to the field (a hardware keyboard's shortcut bar, keyboard.js's moved, #4994)
  function fit() {
    const kb = !!pm && document.documentElement.classList.contains("moved");
    // a thread read at its end stays at its end as it gets shorter (taskthread.js's AT_END_PX)
    const log = box.querySelector(".tt-log");
    const end = log && log.scrollHeight - log.scrollTop - log.clientHeight < 40;
    if (kb && !box.classList.contains("pm-kb")) {
      const r = box.getBoundingClientRect();
      box.style.left = `${r.left}px`;
      box.style.width = `${r.width}px`;
    }
    box.classList.toggle("pm-kb", kb);
    if (!kb) box.style.left = box.style.width = "";
    if (end) log.scrollTop = log.scrollHeight;
  }
  onViewport(fit);

  // Its run in the sessions' state, while it is there: what it does, for the status, Stop and Answer
  function run() {
    const id = pm?.session ? "run-" + pm.session : "";
    return id ? (store.state?.sessions || []).find(s => s.id === id) || null : null;
  }

  function state(s) {
    if (!s) return { kind: "" };
    if (s.state === "permission") return { kind: "permission", words: "Asks to be allowed" };
    if (s.question || s.asks) return { kind: "asking", words: "Asks you something" };
    if (s.state === "working") return { kind: "working", words: "" };
    return { kind: "" };
  }

  function render() {
    if (!pm) return;
    const s = run(), st = state(s);
    backLabel.textContent = pm.project;
    // Not Working: the conversation's last line says it. Answer only where the card over the field can't
    const status = st.kind && st.kind !== "working" ? `<span class="tp-status ${st.kind === "asking" ? "danger" : "caution"}">
        ${glyph(st.kind === "asking" ? "message-circle-question" : "shield-alert")}
        <span>${esc(st.words)}</span>${asksHere(s) && thread.on() ? "" : `<button class="pill tint tp-answer">Answer</button>`}</span>` : "";
    const h = `<h1 class="tp-title">${glyph("bot")} ${esc(pm.name)}</h1>${status ? `<div class="tp-meta">${status}</div>` : ""}`;
    const b = s && st.kind === "working"
      ? `<button class="pill quiet tp-stop" aria-label="Stop">${glyph("square")}<span>Stop</span></button>` : "";
    if (h !== shown.head) head.innerHTML = h;
    if (b !== shown.btns) btns.innerHTML = b;
    shown = { head: h, btns: b };
    thread.show(pm, { kind: st.kind }, s);
  }

  // list: the project's row in the view's model ({id, name})
  // The page slides in over the list as an iPhone app's page; ← and the swipe back slide it off (pageslide.js, #5480)
  const main = () => box.closest(".af-main");
  const leave = () => popPage(main(), () => { close(); on.back(); });

  function open(list) {
    pushPage(main(), () => {
      pm = { uid: "pm:" + list.id, list: list.id, project: list.name, name: `${list.name} PM`, session: "" };
      shown = { head: "", btns: "" };
      box.closest(".tk-app").classList.add("pmed");
      document.body.classList.add("tk-paged");
      render();
    }, { back: leave });
  }

  function close() {
    if (pm) dropPages(main());     // not the task page's, when it closes a PM that wasn't open
    pm = null;
    fit();
    box.closest(".tk-app").classList.remove("pmed");
    document.body.classList.remove("tk-paged");
  }

  box.addEventListener("click", e => {
    if (!pm) return;
    if (e.target.closest(".tp-back")) return leave();
    const s = run();
    if (e.target.closest(".tp-answer") && s) return openDetail(s.id);
    if (e.target.closest(".tp-stop") && s) return post(`/api/sessions/${encodeURIComponent(s.id)}/stop`, {});
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && pm && !document.querySelector(".scrim") && !thread.typing()) leave();
  });

  return { open, close, render, isOpen: () => !!pm, list: () => pm?.list || "" };
}

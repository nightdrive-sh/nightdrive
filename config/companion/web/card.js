// Nightdrive's confirmation card on the phone while you are away (#3184, #4398; lib/cards.py): what Claude asks before
// it sends, switches a device or installs, or what Access set to Ask. It comes over whatever is open, as the screen's
// card does, and stays until it is answered here or at the computer, or its time runs out (then it is a refusal).
// It shows the card whole, as the screen's (config/quickshell/ClaudeConfirm.qml): the tool, where it is from, every
// argument as plain text, what can't be seen written out as ⟨U+…⟩. A card longer than its box allows only once
// scrolled to its end, and Allow counts only a moment after it appears, so a tap meant for what was under it
// doesn't allow. Allow all where the card offers it (Claude made many changes in a row). No tap beside it closes it:
// Deny does.
import { esc, get, post, store, subscribe, toast } from "./api.js";
import { icon } from "./icons.js";
import { inFront } from "./front.js";

const ARM_MS = 700;       // after it appears, before Allow counts (as the screen's armDelay)
const END_PX = 4;         // this close to the end counts as scrolled to it
let open = null;          // { id, el, until, timer, shownAt, sending }; sending: your answer is on its way
let loading = "";

function fieldHtml(f) {
  const text = String(f.text ?? "");
  return `<div class="pfield"><span class="pkey">${esc(f.label)}</span>
    <pre class="pval${f.mono ? " mono" : ""}">${esc(text) || '<span class="pnone">(empty)</span>'}</pre></div>`;
}

function left(until) {
  const s = Math.max(0, Math.round((until - Date.now()) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

async function show(id) {
  loading = id;
  let c;
  try { c = await get(`/api/cards/${encodeURIComponent(id)}`); } catch { c = null; }
  loading = "";
  if (!c?.fields || !waiting().some(x => x.id === id)) return;     // answered meanwhile
  const el = document.createElement("div");
  el.className = "scrim cardscrim";
  el.innerHTML = `<div class="sheet permission ccard" role="alertdialog" aria-label="${esc(c.title)}">
    <div class="row"><span class="sec">${icon("shield", 15)}Claude asks</span><span class="spacer"></span>
      <span class="cleft"></span></div>
    <div class="ptool">${esc(c.title)}${c.source ? ` <span>· ${esc(c.source)}</span>` : ""}</div>
    ${c.heading ? `<div class="chead">${esc(c.heading)}</div>` : ""}
    ${c.note ? `<div class="cnote">${esc(c.note)}</div>` : ""}
    <div class="cbody"><div class="pfields">${c.fields.map(fieldHtml).join("") || '<div class="pnone">Nothing more</div>'}</div></div>
    <div class="chint"></div>
    <div class="row"><span class="spacer"></span>
      <button class="pill" data-answer="deny">Deny</button>
      ${c.rest ? '<button class="pill" data-answer="rest">Allow all</button>' : ""}
      <button class="pill main" data-answer="allow" disabled>${icon("check", 16, 2.2)}Allow</button></div></div>`;
  document.body.append(el);
  open = { id, el, until: c.until, shownAt: Date.now(), timer: setInterval(tick, 1000) };
  const body = el.querySelector(".cbody");
  body.addEventListener("scroll", arm, { passive: true });
  el.addEventListener("click", answer);
  tick();
  setTimeout(arm, ARM_MS);
  requestAnimationFrame(arm);
}

// Allow: once it has been up a moment, and a long card scrolled to its end
function arm() {
  if (!open) return;
  const body = open.el.querySelector(".cbody");
  const seen = body.scrollTop + body.clientHeight >= body.scrollHeight - END_PX;
  const ready = seen && Date.now() - open.shownAt >= ARM_MS;
  for (const b of open.el.querySelectorAll('[data-answer="allow"], [data-answer="rest"]')) b.disabled = !ready;
  open.el.querySelector(".chint").textContent = seen ? "" : "Scroll to the end to allow it";
}

function tick() {
  if (!open) return;
  if (Date.now() > open.until && !open.sending) { close(); return toast("No answer in time: Claude was refused"); }
  open.el.querySelector(".cleft").textContent = `${left(open.until)} left`;
}

async function answer(e) {
  const b = e.target.closest("button[data-answer]");
  if (!b || b.disabled || !open) return;
  const id = open.id, what = b.dataset.answer;
  open.sending = true;
  for (const x of open.el.querySelectorAll("button")) x.disabled = true;
  if (await post(`/api/cards/${encodeURIComponent(id)}/${what}`, {})) {
    if (open?.id === id) close();      // the state may have closed it already and the next card be up (#4777)
    toast(what === "deny" ? "Denied" : "Allowed");
  } else if (open?.id === id) {
    open.sending = false;
    for (const x of open.el.querySelectorAll("button")) x.disabled = false;
    arm();
  }
}

function close() {
  if (!open) return;
  clearInterval(open.timer);
  open.el.remove();
  open = null;
}

const waiting = () => (store.state?.cards || []).filter(c => c.until > Date.now());

subscribe(() => {
  const list = waiting();
  // answered at the computer, or gone with its time; or by you here, the state come before the POST's own answer,
  // which then says how it went
  if (open && !list.some(c => c.id === open.id)) {
    const late = Date.now() > open.until, mine = open.sending;
    close();
    if (!mine) toast(late ? "No answer in time: Claude was refused" : "The card was answered at the computer");
  }
  if (!open && !loading && list.length) show(list[0].id);
});

// On the screen it needs no notification here (#6112)
inFront(() => open ? { el: open.el, log: open.el.querySelector(".cbody"), keys: ["card:" + open.id] } : null);

// The app's tapped notification of a card (protocol.md › Push: its open is "card"): it shows by itself as the state
// comes, so nothing else opens
addEventListener("nightdrive:open-session", e => {
  if (e.detail?.id === "card") e.preventDefault();
});

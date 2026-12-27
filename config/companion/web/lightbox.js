// A message's pictures (Inbox's, and those Claude names: namedpics.js) over the whole screen (#4993), as the desktop Inbox's ImageViewer.qml: a tap on one opens it as
// large as it fits (never larger than it is), its name and place under it. Pinch or a double tap zooms (one finger then
// moves it), a sideways swipe goes to the message's other pictures, a swipe down or up, ×, Esc or Back closes, and the
// message is where it was: the viewer lies over the page and changes nothing under it. ← → step on a keyboard; a click
// beside the picture closes, as the window's. Made here because the page has the browser's zoom off (index.html's
// user-scalable=no) and a link with target=_blank opened nothing in the iOS app's web view: the pictures were links.
// The viewer is a step in the browser's history, so Back closes it (the popstate keeps the state of the step under it).
import { esc } from "./api.js";
import { icon } from "./icons.js";

const ZOOM_MIN_MAX = 4;      // the most zoom at least, of the picture as it fits; more for a large one (its pixels x2)
const DOUBLE_TAP_ZOOM = 2.5;
const DOUBLE_TAP_MS = 300;
const TAP_PX = 10;           // moved less than this: a tap
const DECIDE_PX = 10;        // moved this far with one finger: sideways pages, down or up closes
const PAGE_PART = 0.2;       // let go past this part of the width, or flicked: the next picture
const CLOSE_PX = 110;        // let go this far down or up, or flicked: closed
const FLICK = 0.5;           // px/ms
const SLIDE_MS = 220;

let box = null;              // the open viewer's state

export function openPictures(list, index = 0) {
  if (!list.length) return;
  if (box) close(false);
  const el = document.createElement("div");
  el.className = "lbox";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-label", "Pictures");
  el.innerHTML = `
    <div class="lb-track">${list.map(p => `<div class="lb-slide"><img src="${esc(p.url)}" alt="${esc(p.name)}"
      draggable="false"></div>`).join("")}</div>
    <button class="lb-close" aria-label="Close">${icon("x", 22)}</button>
    ${list.length > 1 ? `<button class="lb-step lb-prev" aria-label="Previous picture">${icon("chevron-left", 26)}</button>
      <button class="lb-step lb-next" aria-label="Next picture">${icon("chevron-right", 26)}</button>` : ""}
    <div class="lb-foot"><span class="lb-name"></span><span class="lb-n"></span></div>`;
  document.body.append(el);
  box = { el, list, index: Math.max(0, Math.min(list.length - 1, index)), s: 1, x: 0, y: 0, t: null, lastTap: null,
          focus: document.activeElement };
  el.addEventListener("touchstart", touchStart, { passive: false });
  el.addEventListener("touchmove", touchMove, { passive: false });
  el.addEventListener("touchend", touchEnd);
  el.addEventListener("touchcancel", touchEnd);
  // Safari's own pinch (the page's zoom, which iOS allows despite user-scalable=no) and a trackpad's on an iPad
  for (const ev of ["gesturestart", "gesturechange"]) el.addEventListener(ev, gesture, { passive: false });
  el.addEventListener("wheel", wheel, { passive: false });
  el.addEventListener("click", click);
  history.pushState({ ...history.state, lbox: true }, "");
  page(box.index, false);
  el.querySelector(".lb-close").focus({ preventScroll: true });
}

// shut; back: the history's step taken back too (it is gone already when Back closed it)
function close(back = true) {
  if (!box) return;
  const { el, focus } = box;
  box = null;
  el.remove();
  if (back && history.state?.lbox) {
    backing = true;     // its popstate is still the viewer's, though the viewer has gone
    history.back();
  }
  if (focus?.isConnected) focus.focus({ preventScroll: true });
}

// The viewer's step left (its ×, Back): the popstate is the viewer's, and the views under it (inbox.js) skip it: an iPad
// turned while it was open is narrow now, and the Inbox took a pop onto its wide step for Back out of the message.
// Registered before inbox.js's (it imports this file), so the flag is set when theirs runs
let leaving = false, backing = false;
export const viewerPop = () => leaving;
addEventListener("popstate", () => {
  if (!backing && (!box || history.state?.lbox)) return;
  backing = false;
  leaving = true;
  setTimeout(() => { leaving = false; }, 0);
  close(false);
});

// Another view opening over everything (a session's, a task's or Ask's from a tapped notification) would open under the viewer:
// it goes first, its step replaced by the one under it, as the other view pushes its own right after (capture: before
// their listeners)
for (const what of ["session", "task"]) addEventListener("nightdrive:open-" + what, () => {
  if (!box) return;
  if (history.state?.lbox) {
    const { lbox, ...under } = history.state;
    history.replaceState(under, "");
  }
  close(false);
}, { capture: true });
document.addEventListener("keydown", e => {
  if (!box) return;
  const k = e.key;
  if (k === "Escape" || k === " " || k === "Enter" && !e.target.closest?.("button")) close();
  else if (k === "ArrowRight" || k === "l" || k === "j") step(1);
  else if (k === "ArrowLeft" || k === "h" || k === "k") step(-1);
  else return;
  e.preventDefault();
  e.stopImmediatePropagation();     // the view's Esc under it (out of the Inbox) waits for the next one
}, { capture: true });

const width = () => box.el.clientWidth;
const slide = () => box.el.querySelectorAll(".lb-slide")[box.index];
const img = () => slide().querySelector("img");

function step(d) {
  const n = box.list.length;
  if (n > 1) page((box.index + d + n) % n);
}

// To picture i, the track sliding there (animated) or jumping; the one left goes back to its fit
function page(i, animate = true) {
  if (i !== box.index) zoomTo(1, 0, 0, false);
  box.index = i;
  track(0, animate);
  const p = box.list[i];
  box.el.querySelector(".lb-name").textContent = p.name || "";
  box.el.querySelector(".lb-n").textContent = box.list.length > 1 ? `${i + 1} / ${box.list.length}` : "";
}

function track(dx, animate) {
  const t = box.el.querySelector(".lb-track");
  t.style.transition = animate ? `transform ${SLIDE_MS}ms cubic-bezier(.2, .7, .3, 1)` : "";
  t.style.transform = `translateX(${-box.index * width() + dx}px)`;
}

// The current picture's zoom s and offset x, y (from its fitted place, in px), kept within what it covers
function zoomTo(s, x, y, animate = true, free = false) {
  const im = img();
  if (!free) {
    s = Math.max(1, Math.min(maxZoom(im), s));
    const sx = Math.max(0, (im.offsetWidth * s - width()) / 2), sy = Math.max(0, (im.offsetHeight * s - box.el.clientHeight) / 2);
    x = Math.max(-sx, Math.min(sx, x));
    y = Math.max(-sy, Math.min(sy, y));
  }
  Object.assign(box, { s, x, y });
  im.style.transition = animate ? `transform ${SLIDE_MS}ms ease-out` : "";
  im.style.transform = s === 1 && !x && !y ? "" : `translate(${x}px, ${y}px) scale(${s})`;
  box.el.classList.toggle("zoomed", s > 1);
}

const maxZoom = im => Math.max(ZOOM_MIN_MAX, 2 * (im.naturalWidth || 0) / (im.offsetWidth || 1));

// A point on the screen, as an offset from the picture's fitted centre (the slide's)
function fromCentre(px, py) {
  const r = box.el.getBoundingClientRect();
  return [px - r.left - r.width / 2, py - r.top - r.height / 2];
}

// Zoom to s about the screen point (px, py): what is under it stays under it
function zoomAt(s, px, py, from = box, animate = true, free = false) {
  const [cx, cy] = fromCentre(px, py);
  const k = s / from.s;
  zoomTo(s, cx - (cx - from.x) * k, cy - (cy - from.y) * k, animate, free);
}

const dist = (a, b) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
const mid = (a, b) => [(a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2];

function touchStart(e) {
  if (e.target.closest("button")) return;       // × and the arrows are taps of their own (click)
  e.preventDefault();
  const ts = e.touches;
  if (ts.length >= 2) {
    settle();       // a second finger in a swipe: the swipe's track and fade go back first
    const [mx, my] = mid(ts[0], ts[1]);
    box.t = { mode: "pinch", d0: dist(ts[0], ts[1]), mx, my, from: { s: box.s, x: box.x, y: box.y } };
  } else {
    const p = ts[0];
    box.t = { mode: null, x0: p.clientX, y0: p.clientY, at: Date.now(), from: { s: box.s, x: box.x, y: box.y },
              pts: [[p.clientX, p.clientY, Date.now()]], moved: false };
  }
}

function touchMove(e) {
  const t = box?.t;
  if (!t) return;
  e.preventDefault();
  const ts = e.touches;
  if (t.mode === "pinch") {
    if (ts.length < 2) return;
    const [mx, my] = mid(ts[0], ts[1]);
    // zoom about where the fingers began, then moved with them; a little under the fit while held, back on let go
    const s = Math.max(0.6, Math.min(maxZoom(img()) * 1.2, t.from.s * dist(ts[0], ts[1]) / t.d0));
    zoomAt(s, t.mx, t.my, t.from, false, true);
    zoomTo(box.s, box.x + mx - t.mx, box.y + my - t.my, false, true);
    return;
  }
  const p = ts[0], dx = p.clientX - t.x0, dy = p.clientY - t.y0;
  t.pts.push([p.clientX, p.clientY, Date.now()]);
  if (t.pts.length > 6) t.pts.shift();
  if (!t.moved && Math.hypot(dx, dy) >= TAP_PX) t.moved = true;
  if (!t.mode) {
    if (box.s > 1) t.mode = "pan";
    else if (Math.abs(dx) >= DECIDE_PX || Math.abs(dy) >= DECIDE_PX) t.mode = Math.abs(dx) > Math.abs(dy) ? "page" : "drop";
    else return;
  }
  if (t.mode === "pan") zoomTo(box.s, t.from.x + dx, t.from.y + dy, false);
  else if (t.mode === "page") {
    const n = box.list.length, edge = box.index === 0 && dx > 0 || box.index === n - 1 && dx < 0;
    track(edge ? dx / 3 : dx, false);     // past the first or the last it gives, and comes back
  } else {
    img().style.transition = "";
    img().style.transform = `translateY(${dy}px)`;
    box.el.style.setProperty("--lb-fade", String(Math.max(0.3, 1 - Math.abs(dy) / 400)));
  }
}

// A sideways or downward swipe given up (a pinch took over): the track and the picture back in place
function settle() {
  const mode = box.t?.mode;
  if (mode === "page") track(0, true);
  if (mode === "drop") {
    img().style.transform = "";
    box.el.style.removeProperty("--lb-fade");
  }
}

// Speed at let go over the last few points, px/ms: [x, y]
function speed(t) {
  const a = t.pts[0], b = t.pts[t.pts.length - 1], ms = Math.max(1, b[2] - a[2]);
  return [(b[0] - a[0]) / ms, (b[1] - a[1]) / ms];
}

function touchEnd(e) {
  const t = box?.t;
  if (!t) return;
  if (t.mode === "pinch") {
    if (e.touches.length) {       // one finger left on: it moves the picture on from here
      const p = e.touches[0];
      box.t = { mode: "pan", x0: p.clientX, y0: p.clientY, from: { s: box.s, x: box.x, y: box.y }, pts: [[p.clientX, p.clientY, Date.now()]], moved: true };
    } else box.t = null;
    const [mx, my] = [t.mx, t.my];
    if (box.s < 1) zoomTo(1, 0, 0);
    else if (box.s > maxZoom(img())) zoomAt(maxZoom(img()), mx, my);
    else zoomTo(box.s, box.x, box.y);      // within what it covers
    return;
  }
  if (e.touches.length) return;
  box.t = null;
  const p = e.changedTouches[0], dx = p.clientX - t.x0, dy = p.clientY - t.y0, [vx, vy] = speed(t);
  if (t.mode === "page") {
    const d = -dx > width() * PAGE_PART || vx < -FLICK ? 1 : dx > width() * PAGE_PART || vx > FLICK ? -1 : 0;
    const i = box.index + d;
    if (i >= 0 && i < box.list.length && d) page(i); else track(0, true);
  } else if (t.mode === "drop") {
    if (Math.abs(dy) > CLOSE_PX || Math.abs(vy) > FLICK) return close();
    img().style.transition = `transform ${SLIDE_MS}ms ease-out`;
    img().style.transform = "";
    box.el.style.removeProperty("--lb-fade");
  } else if (!t.moved && Date.now() - t.at < 500) tap(p.clientX, p.clientY);
}

// One tap shows or hides the name and buttons (iOS Photos' way); two zoom in there, or back to the fit
function tap(x, y) {
  const last = box.lastTap, now = Date.now();
  if (last && now - last.at < DOUBLE_TAP_MS && Math.hypot(x - last.x, y - last.y) < 40) {
    clearTimeout(last.timer);
    box.lastTap = null;
    return box.s > 1 ? zoomTo(1, 0, 0) : zoomAt(DOUBLE_TAP_ZOOM, x, y);
  }
  box.lastTap = { x, y, at: now, timer: setTimeout(() => { if (box) box.el.classList.toggle("bare"); }, DOUBLE_TAP_MS) };
}

// A mouse's click (touch's taps are handled above, and their click comes after a preventDefault'd start never)
function click(e) {
  if (e.target.closest(".lb-close")) return close();
  if (e.target.closest(".lb-prev")) return step(-1);
  if (e.target.closest(".lb-next")) return step(1);
  if (e.target.closest(".lb-slide") && !e.target.closest("img")) close();     // beside the picture, as the window's
}

// A trackpad's pinch: Safari's gesture events (a touch's pinch is touchMove's, the gesture's events also come then)
function gesture(e) {
  e.preventDefault();
  if (!box || box.t) return;
  if (e.type === "gesturestart") box.g = { s: box.s, x: box.x, y: box.y };
  else if (box.g) zoomAt(box.g.s * e.scale, e.clientX, e.clientY, box.g, false);
}

// Turned (an iPad) or resized: the track's place is in px, and the zoom's bounds changed with it
addEventListener("resize", () => {
  if (!box) return;
  track(0, false);
  zoomTo(1, 0, 0, false);
});

// Chromium's trackpad pinch and Ctrl + wheel come as a wheel with ctrlKey; a plain wheel moves a zoomed picture
function wheel(e) {
  e.preventDefault();
  if (e.ctrlKey) zoomAt(box.s * Math.exp(-e.deltaY / 100), e.clientX, e.clientY, box, false);
  else if (box.s > 1) zoomTo(box.s, box.x - e.deltaX, box.y - e.deltaY, false);
}

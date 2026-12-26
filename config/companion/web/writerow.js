// Web kit: ClaudeThread, AppSendButton (config/companion/kit/README.md)
// The row for writing to Claude under a conversation (#4990), one for every thread: a task's and a project manager's
// (taskthread.js) and a session's or Ask Claude's (writebar.js). Untouched it is one row, its hint between the buttons
// (#6027, writerow.css); written in, the words are two lines tall and grow up to MAX_LINES, and under them is the row of buttons (#5792): Picture (msgpics.js, #4793) at the left, at the
// right the microphone while it is empty (fieldmic.js: dictation into it) or Send once it has words or a picture: the
// kit's arrow (AppSendButton.qml), as the desktop's fields have it (#5752). Pictures picked are in the box too, as the
// desktop's (ClaudePaste), but over the words: under them are the buttons (#5938).
// Send sends the pictures first (the message names them by the paths the computer kept them at), then the words through
// send(words, files, ctx, dictated); its false brings the words back into the field (unless something new was written
// meanwhile), and the pictures stay for Send again, sent already. ⌘ or Ctrl + Enter sends (an iPad's keyboard); Enter
// alone is a new line, as on a phone's keyboard.
import { icon } from "./icons.js";
import { toast } from "./api.js";
import { messagePictures } from "./msgpics.js";
import { canDictate, fieldMic } from "./fieldmic.js";

const MAX_LINES = 8;       // then it scrolls inside: the conversation keeps most of a phone's screen

// opts: send(words, files, ctx, dictated: talked with the microphone held) → true once they got there; pictures() → msgpics.js's place for them, null while none
// can go; begin() → ctx, taken before the pictures go (the task it was written for); changed() as the row's height
// changes. Returns { el, area, fit(), put(words), clear(), typing(), hint(text), refresh(), tools(html) }
export function writeRow({ send, pictures, begin = () => null, changed = () => {} }) {
  const el = document.createElement("div");
  el.className = "wrow";
  // Every button inside the field's box, under the words so they have its whole width (#5792): Picture, then at the
  // right the view's own (tools(), a session's Stop) and the microphone or Send
  el.innerHTML = `<div class="wr-field"><textarea rows="1" enterkeyhint="enter"></textarea>
      <button class="wr-pic" aria-label="Picture">${icon("plus", 22)}</button>
      <span class="wr-tools"></span>
      <button class="wr-mic" aria-label="Dictate">${icon("mic", 21)}</button>
      <button class="wr-go" aria-label="Send">${icon("arrow-up", 23, 2)}</button></div>`;
  const area = el.querySelector("textarea"), picBtn = el.querySelector(".wr-pic");
  const micBtn = el.querySelector(".wr-mic"), goBtn = el.querySelector(".wr-go");
  let toolsHtml = "", uploading = false, sending = false, pics = null, mic = null;
  pics = messagePictures(el.querySelector(".wr-field"), picBtn, area, { to: () => pictures(), changed: () => { swap(); changed(); } });
  mic = canDictate ? fieldMic(micBtn, area, { put: w => { area.value = w; fit(); }, send: () => go(true),
                                     changed: swap }) : null;

  // The microphone while there is nothing to send (and while it listens, to stop it), Send otherwise
  function swap() {
    const has = !!area.value.trim() || pics?.count() > 0;
    const talk = !!mic && (mic.listening() || !has);
    micBtn.hidden = !talk;
    goBtn.hidden = talk;
    picBtn.hidden = !pictures();
    el.classList.toggle("has-words", has);
    el.classList.toggle("rest", !has && document.activeElement !== area);
  }

  // As tall as its words, up to MAX_LINES
  function fit() {
    // The row keeps its height while the words are measured: smaller for that moment, it made the conversation over it
    // taller, whose scroll at its end then went up by as much and stayed there once the row was back: with three
    // lines or more the thread jumped up at each key, and back with the next line that came (#5887)
    el.style.height = `${el.offsetHeight}px`;
    swap();       // first: with words the field is their whole width (writerow.css)
    area.style.height = "0px";      // then scrollHeight is the words' own, not the box's
    // border-box: its height is the words, their padding and the border (scrollHeight has the first two)
    const st = getComputedStyle(area);
    const edge = area.offsetHeight - area.clientHeight;
    const most = (parseFloat(st.lineHeight) || 22) * MAX_LINES + parseFloat(st.paddingTop) + parseFloat(st.paddingBottom) + edge;
    area.style.height = `${Math.min(area.scrollHeight + edge, most)}px`;
    el.style.height = "";
    changed();
  }

  async function go(dictated = false) {
    mic?.stop();
    const words = area.value.trim();
    const withPics = pics.count() > 0;
    if (!words && !withPics) return area.focus();
    // one at a time: a second Send while the first is on its way sent its pictures again (#4990's review)
    if (uploading || sending) return;
    if (pics.busy()) return toast("A picture is still being made ready");
    // Ask Claude went to the Hub's since they were picked (the computer went off): they can't go with it there
    if (withPics && !pictures()) return toast("Pictures go only with the computer on: take them out to send the words", true);
    const ctx = begin();
    let files = [];
    if (withPics) {
      uploading = true;
      area.readOnly = true;     // words typed during the upload would be lost
      try {
        files = await pics.send();
      } catch (e) {
        return toast(e.message || "The picture didn't go", true);
      } finally {
        uploading = false;
        area.readOnly = false;
      }
    }
    area.value = "";
    fit();
    sending = true;
    let ok = false;
    try { ok = await send(words, files, ctx, dictated); } finally { sending = false; }
    if (ok) pics.clear();
    else if (!area.value.trim()) { area.value = words; fit(); }
  }

  // Touched, it opens to its two lines; left empty, it is one row again
  for (const ev of ["focus", "blur"]) area.addEventListener(ev, fit);
  area.addEventListener("input", () => { mic?.stop(); fit(); });
  area.addEventListener("keydown", e => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go(); }
    // Esc is the field's (it lets go of it), not the view's under it, which closes on Esc
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (mic?.listening()) return mic.stop();
      area.blur();
    }
  });
  goBtn.addEventListener("click", () => go());
  // A tap on the box itself, between the buttons too, is a tap on the words; pressed it keeps the keyboard up
  const box = el.querySelector(".wr-field");
  box.addEventListener("click", e => { if (e.target === e.currentTarget) area.focus(); });
  box.addEventListener("pointerdown", e => { if (e.target === e.currentTarget) e.preventDefault(); });
  // Pressed, Send would take the focus and the keyboard would drop between words: the field keeps it
  goBtn.addEventListener("pointerdown", e => e.preventDefault());
  swap();

  return {
    el, area, fit,
    put(words) { area.value = words; fit(); },
    // What is half written, and put back once its thread is (taskthread.js back)
    draft: () => ({ words: area.value, pics: pics.list() }),
    restore(d) { area.value = d.words; pics.put(d.pics); fit(); },
    // Another thread's: its words and pictures go
    clear() { mic?.stop(); area.value = ""; pics.clear(); fit(); },
    typing: () => document.activeElement === area,
    // what it says while empty (messagehint.js), its name too
    hint(text) {
      if (area.placeholder === text) return;
      area.placeholder = text;
      area.setAttribute("aria-label", text.replace(/…$/, ""));
    },
    refresh: swap,          // pictures() may say otherwise now (the computer came or went)
    // the view's buttons in the box, before the microphone or Send (Stop while Claude works: detail.js, ask.js); "" for none
    tools(html) {
      // compared as given: innerHTML reads back otherwise written, and a Stop made anew under the finger loses its press
      if (html === toolsHtml) return;
      toolsHtml = html;
      el.querySelector(".wr-tools").innerHTML = html;
    },
  };
}

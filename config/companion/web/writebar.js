// The session view's field for writing (#3370): under the conversation, not a box over it, so the
// conversation scrolls while you write and you see what you answer. Write opens it (and a tap on Answer: talking is
// the button's, a tap is for the keyboard) in place of the view's buttons (app.css), × or Esc gives them back; it
// stays open after Send for the next words.
// It is an element of its own beside the footer, which frame() redraws with every state: the words being written
// survive that. Send goes the way every other way of sending into a session goes (compose.js send: your words show
// at once at the end of the conversation, faded, pending.js); words that don't get there come back into the field.
// Its Picture button sends pictures with the words (msgpics.js, #4793): a session names them in its message, kept
// where the desktop keeps a pasted one; Ask Claude attaches them.
import { icon } from "./icons.js";
import { send } from "./compose.js";
import { toast } from "./api.js";
import { messagePictures, withPictures } from "./msgpics.js";

const MAX_LINES = 8;       // then it scrolls inside: the conversation keeps most of a phone's screen

// The bar inside the view's element el, for session id. atEnd() and toEnd() keep the conversation's end in sight
// as the field opens, grows and shrinks; to(words, pictures): where the words go instead of the session (Ask Claude's
// view, ask.js), true once they got there; pictures(): where a picture goes (msgpics.js's to), null while none can.
// Returns { open, put(words), shown(visible) }.
export function writeBar(el, id, { atEnd, toEnd, to = (words, files) => send(id, withPictures(words, files)),
                                   pictures = () => `session:${id}`, label = "Write to the session" }) {
  const bar = document.createElement("div");
  bar.className = "wbar";
  bar.hidden = true;
  // One row in place of the view's buttons, as a chat's: × back to them, the words, Send at the words' last line
  bar.innerHTML = `<button class="close" aria-label="Close the field">${icon("x", 18)}</button>
    <button class="pic" aria-label="Picture">${icon("image-plus", 19)}</button>
    <textarea rows="1" placeholder="Write it" enterkeyhint="enter" aria-label="${label}"></textarea>
    <button class="go" aria-label="Send">${icon("send", 18)}</button>`;
  el.querySelector(".dfoot").before(bar);
  const area = bar.querySelector("textarea");
  let opened = false, allowed = true, uploading = false;
  const picBtn = bar.querySelector(".pic");
  const pics = messagePictures(bar, picBtn, area, { to: pictures, changed: () => { if (atEnd()) toEnd(); } });

  // As tall as its words, up to MAX_LINES; the conversation keeps its end in sight while it grows
  const fit = () => {
    const end = atEnd();
    area.style.height = "0px";      // then scrollHeight is the words' own, not the box's
    // border-box: its height is the words, their padding and the border (scrollHeight has the first two)
    const st = getComputedStyle(area);
    const edge = area.offsetHeight - area.clientHeight;
    const most = (parseFloat(st.lineHeight) || 22) * MAX_LINES + parseFloat(st.paddingTop) + parseFloat(st.paddingBottom) + edge;
    area.style.height = `${Math.min(area.scrollHeight + edge, most)}px`;
    if (end) toEnd();
  };
  const show = () => {
    const end = atEnd();
    bar.hidden = !(opened && allowed);
    picBtn.hidden = !pictures();
    el.classList.toggle("writing", !bar.hidden);
    if (end) toEnd();
  };
  const open = () => {
    opened = true;
    show();
    fit();
    area.focus();
  };
  const close = () => {
    opened = false;
    area.blur();
    show();
  };
  const go = async () => {
    const words = area.value.trim();
    const withPics = pics.count() > 0;
    if (!words && !withPics) return area.focus();
    if (uploading) return;
    if (pics.busy()) return toast("A picture is still being made ready");
    // Ask Claude went to the Hub's since they were picked (the computer went off): they can't go with it there
    if (withPics && !pictures()) return toast("Pictures go only with the computer on: take them out to send the words", true);
    // The pictures first: the message names them by the paths the computer kept them at. One that didn't go keeps
    // the words and the pictures in the field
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
    area.focus();          // the keyboard stays up for the next words
    // Not there: back in the field, unless something new was written meanwhile (Send again is at the end too); the
    // pictures stay for it, sent already
    if (await to(words, files)) pics.clear();
    else if (!area.value.trim()) { area.value = words; fit(); }
  };

  area.addEventListener("input", fit);
  area.addEventListener("keydown", e => {
    // ⌘ or Ctrl + Enter sends (an iPad's keyboard); Enter alone is a new line, as on the phone's keyboard
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go(); }
    // Esc closes the field, not the view under it (detail.js closes the view on Esc)
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
  });
  bar.querySelector(".go").addEventListener("click", go);
  // Pressed, the button would take the focus and the keyboard would drop between words: the field keeps it
  bar.querySelector(".go").addEventListener("pointerdown", e => e.preventDefault());
  bar.querySelector(".close").addEventListener("click", close);
  // The bar's clicks are its own: the view's handler (detail.js) acts on the buttons under it
  bar.addEventListener("click", e => e.stopPropagation());

  return {
    open,
    // words to check before they go (Ask Claude's, dictated while Claude is still on the last request)
    put(words) { area.value = words; open(); },
    // Hidden while a question or a permission is what the session waits on (its answers are the footer's); the
    // words written stay in it
    shown(visible) {
      if (visible === allowed) return;
      allowed = visible;
      show();
    },
  };
}

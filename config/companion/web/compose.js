// The box for a session's Answer and for a new session: its title says where the words go (the one it was opened for,
// no menu), the big button to hold and talk (let go and it is sent, as the panel's), and Write for the keyboard
// instead. Enter as the panel's: into a session as its prompt, into the window only when that window is a session's.
// With words, the box gives them to it instead of sending (a question's Own answer, question.js): it returns true
// when they went. write opens the box at its keyboard, text already in it (words that didn't get there; the session view writes in
// a field of its own, writebar.js).
// Sent, the box goes at once, without a word; when the words don't get there (post's toast says why), it opens again
// with them in it.
// Written into a session, Picture sends pictures with the words (msgpics.js, #4793), as the session view's field does.
import { esc, post, sheet, store, toast } from "./api.js";
import { messagePictures, withPictures } from "./msgpics.js";
import { icon } from "./icons.js";
import { holdToTalk, Recognition } from "./speech.js";
import { track } from "./pending.js";
import { messageHint } from "./messagehint.js";

// Where the words go, as a request
function pathFor(t) {
  return t === "window" ? "/api/send" : t === "new" ? "/api/sessions/new" : `/api/sessions/${encodeURIComponent(t)}/send`;
}

function session(t) {
  return store.state?.sessions?.find(x => x.id === t);
}

function nameOf(t) {
  if (t === "window") return store.state?.active?.name || "the window with the keyboard";
  if (t === "new") return "a new session";
  const s = session(t);
  return s?.name || s?.project || "a session";
}

// What its empty field says: Claude's as every field to it; the words for a question or another window aren't a message
function hintOf(t, own) {
  if (own) return "Your own answer…";
  if (t === "new") return messageHint({ started: false });
  const s = session(t === "window" ? store.state?.active?.session : t);
  return s || t !== "window" ? messageHint({ pm: !!s?.pm }) : `Write to ${nameOf(t)}…`;
}

// Sends the words to t; true when it went. Shared with the panel (dictate.js).
export async function send(t, words) {
  const submit = t === "window" ? "session" : true;     // the server decides for the window, when it types
  // into a session: shown in its view at once, faded, until its log has them (pending.js)
  const ok = t === "window" || t === "new" ? await post(pathFor(t), { text: words, submit })
    : await track(t, words, sendId => post(pathFor(t), { text: words, submit, id: sendId }, { whole: true }));
  // Sent, nothing is said: the words show where they went (the session's view and its tile, the panel under its
  // button). A new session is the exception: its tile takes a few seconds to come.
  if (ok && t === "new") toast("A new session starts on the desktop");
  return ok;
}

export function compose(target = "window", { title: own, words: give, write: typing = false, text = "" } = {}) {
  const t = target === "window" || target === "new" || session(target) ? target : "window";
  const title = own || (t === "new" ? "New session" : t === "window" ? `Send to ${nameOf(t)}` : `Answer ${nameOf(t)}`);
  const deliver = give || (w => send(t, w));
  const s = sheet(`
    <div class="row"><span class="sec">${esc(title)}</span><span class="spacer"></span>
      <button class="close" aria-label="Close">${icon("x", 18)}</button></div>
    <button class="mic" aria-label="Hold to dictate">${icon("mic", 44, 1.6)}</button>
    <div class="hint said" aria-live="polite"></div>
    <div class="writing" hidden>
      <textarea placeholder="${esc(hintOf(t, !!give))}"></textarea>
      <div class="row cm-send"><button class="pill pic" hidden>${icon("image-plus", 16)}Picture</button><span class="spacer"></span>
        <button class="pill main go">${icon("arrow-up", 16, 1.75)}Send</button></div>
    </div>
    <div class="row"><button class="pill write">${icon("keyboard", 16)}Write</button></div>`);
  const said = s.el.querySelector(".said");
  const writing = s.el.querySelector(".writing");
  const area = s.el.querySelector("textarea");
  const write = () => {
    writing.hidden = false;
    s.el.querySelector(".write").parentElement.hidden = true;
    area.focus();
  };
  // Again with the same deliver and title: the session may be gone by then, and its words mustn't go to the window
  const go = async words => {
    s.close();
    if (!await deliver(words)) compose(t, { title, words: deliver, write: true, text: words });
  };
  area.value = text;
  s.el.querySelector(".close").onclick = s.close;
  s.el.querySelector(".write").onclick = write;
  // Pictures only into a session of its own (not the window with the keyboard, a new one or a question's answer)
  const picBtn = s.el.querySelector(".pic");
  const pics = !give && t !== "window" && t !== "new"
    ? messagePictures(s.el.querySelector(".cm-send"), picBtn, area, { to: () => `session:${t}` }) : null;
  picBtn.hidden = !pics;
  let uploading = false;
  // Written or dictated, the words go with the pictures picked
  const goWith = async words => {
    if (!pics?.count()) return go(words);
    if (uploading) return;
    if (pics.busy()) return toast("A picture is still being made ready");
    uploading = true;
    area.readOnly = true;
    try {
      go(withPictures(words, await pics.send()));
    } catch (e) {
      toast(e.message || "The picture didn't go", true);
    } finally {
      uploading = false;
      area.readOnly = false;
    }
  };
  s.el.querySelector(".go").onclick = () => {
    const words = area.value.trim();
    if (!words && !pics?.count()) return area.focus();
    goWith(words);
  };
  const mic = s.el.querySelector(".mic");
  // Write asked for, or no speech recognition here (the keyboard's own microphone key dictates into the box)
  if (!Recognition || typing) {
    mic.hidden = true;
    return write();
  }
  holdToTalk(mic, {
    started: () => { said.textContent = "Listening…"; },
    heard: words => { said.textContent = `“${words}”`; },
    done: words => {
      said.textContent = words ? `“${words}”` : "";
      if (words) goWith(words);
    },
  });
}

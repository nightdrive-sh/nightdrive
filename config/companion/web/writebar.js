// The field for writing in a session's view and Ask Claude's (#3370): the row every thread has (writerow.js, #4990)
// under the conversation, not a box over it, so the conversation scrolls while you write and you see what you answer.
// At the computer Write opens it (and a tap on Answer: talking is the button's, a tap is for the keyboard) in place of
// the view's buttons (app.css); a tap on the conversation or Esc gives them back, the words kept (a × beside it took
// the words' room, #5752). It stays open after Send for the next words. Docked (a session's view while you are away,
// detail.js) it is always there, as a project manager's page has it; Esc only lets go of the field.
// It is an element of its own beside the footer, which frame() redraws with every state: the words being written
// survive that, and a change between the two ways. Send goes the way every other way of sending into a session goes
// (compose.js send: your words show at once at the end of the conversation, faded, pending.js); words that don't get
// there come back into the field.
import { send } from "./compose.js";
import { withPictures } from "./msgpics.js";
import { writeRow } from "./writerow.js";

// What in a conversation takes a tap for itself: links, folds, pictures, players, another session's message
// (threadline.js) and an added task's card (addedcard.js)
const OWN_TAP = "a, button, img, input, label, summary, audio, video, [role=button], [data-from], [data-added]";

// The bar inside the view's element el, for session id. atEnd() and toEnd() keep the conversation's end in sight
// as the field opens, grows and shrinks; to(words, pictures): where the words go instead of the session (Ask Claude's
// view, ask.js), true once they got there; pictures(): where a picture goes (msgpics.js's to), null while none can.
// Returns { open, rest, put(words), shown(visible), dock(on), tools(html) }.
export function writeBar(el, id, { atEnd, toEnd, to = (words, files) => send(id, withPictures(words, files)),
                                   pictures = () => `session:${id}`, label = "Write to the session" }) {
  const bar = document.createElement("div");
  bar.className = "wbar";
  bar.hidden = true;
  let opened = false, allowed = true, docked = false;
  const keepEnd = () => { if (atEnd()) toEnd(); };
  const row = writeRow({ send: (words, files) => to(words, files), pictures, label, changed: keepEnd,
                         escape: () => docked ? row.area.blur() : close() });
  row.placeholder("Write it");
  bar.append(row.el);
  el.querySelector(".dfoot").before(bar);

  const show = () => {
    const end = atEnd();
    bar.hidden = !((opened || docked) && allowed);
    row.refresh();
    el.classList.toggle("writing", !bar.hidden && !docked);
    el.classList.toggle("docked", docked);
    if (end) toEnd();
  };
  const open = () => {
    opened = true;
    show();
    row.fit();
    row.focus();
  };
  const close = () => {
    opened = false;
    row.area.blur();
    show();
  };

  // A tap on the conversation, not on what does something of its own there (a link, steps to unfold, a picture), nor
  // the end of selecting its text
  el.querySelector(".log").addEventListener("click", e => {
    // hidden: a question or a permission waits, and the field comes back after it
    if (bar.hidden || docked || e.target.closest(OWN_TAP) || String(getSelection())) return;
    close();
  });
  // The bar's clicks are its own: the view's handler (detail.js) acts on the buttons under it, and on the view's own
  // put inside the field (tools: Stop)
  bar.addEventListener("click", e => { if (!e.target.closest(".wr-tools")) e.stopPropagation(); });

  return {
    open,
    // the view goes out of sight (Ask Claude's drawer): the field stays only while it holds words
    rest() { if (row.area.value.trim()) row.area.blur(); else close(); },
    // words to check before they go (Ask Claude's, dictated while Claude is still on the last request)
    // after those written there already
    put(words) { row.put([row.area.value.trimEnd(), words].filter(Boolean).join(" ")); open(); },
    // Hidden while a question or a permission is what the session waits on (its answers are the footer's); the
    // words written stay in it
    shown(visible) {
      if (visible === allowed) return;
      allowed = visible;
      show();
    },
    tools: row.tools,       // the view's buttons inside the field (writerow.js)
    // Always there (away from the computer), or behind Write; what is written stays either way
    dock(on) {
      if (on === docked) return;
      docked = on;
      // back at the computer it stays open while it holds words or the keyboard: they aren't hidden behind Write
      if (!on) opened = row.typing() || !!row.area.value.trim();
      show();
      if (!bar.hidden) row.fit();
    },
  };
}

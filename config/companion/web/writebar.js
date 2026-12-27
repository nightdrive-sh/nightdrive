// The field for writing in a session's view (detail.js) and Ask Claude's (ask.js): the row every thread has
// (writerow.js, #4990), always there under the conversation (#6027: at the computer it was behind Write and Answer).
// It is an element of its own beside what the view redraws with every state, so the words being written survive that;
// and they are kept as the view closes, for when it opens again. Send goes the way every other way of sending into a
// session goes (compose.js send: your words show at once at the end of the conversation, faded, pending.js); words that
// don't get there come back into the field.
import { send } from "./compose.js";
import { withPictures } from "./msgpics.js";
import { writeRow } from "./writerow.js";
import { returningToo } from "./returnto.js";

const drafts = new Map();     // session → { words, put } of its newest field, written and not sent

// Over the page's own Reload (returnto.js): before the views, whose fields take their words as they open
returningToo("words", {
  now: () => [...drafts].filter(([, d]) => d.words.trim()).map(([id, d]) => [id, d.words]),
  open: kept => { for (const [id, words] of kept) drafts.set(id, { words, put: () => {} }); },
});

// The bar at the end of the element el, for session id. atEnd() and toEnd() keep the conversation's end in sight as the
// field grows and shrinks; to(words, pictures, dictated): where the words go instead of the session (Ask Claude's
// view), true once they got there; pictures(): where a picture goes (msgpics.js's to), null while none can.
// Returns { rest, put(words), shown(visible), hint(text), tools(html) }.
export function writeBar(el, id, { atEnd, toEnd, to = (words, files) => send(id, withPictures(words, files)),
                                   pictures = () => `session:${id}` }) {
  const kept = drafts.get(id)?.words;
  const draft = { words: kept || "", put: words => row.put(words) };
  drafts.set(id, draft);
  let row = null;
  const changed = () => {
    if (!row) return;       // writeRow is still making it
    if (atEnd()) toEnd();
    const now = drafts.get(id), was = draft.words, words = row.area.value;
    draft.words = words;
    if (now === draft || words === was) return;
    // The view was closed and opened again while this one's words were on their way: sent, they aren't the newer
    // field's to send once more; not sent, they come back into it, but never over what was written there since
    if (!words) { if (now.words === was) now.put(""); } else if (!now.words.trim()) now.put(words);
  };
  row = writeRow({ send: to, pictures, changed });
  const bar = row.el;
  el.append(bar);
  // The bar's clicks are its own: the view's handler acts only on its own buttons put inside the field (tools: Stop)
  bar.addEventListener("click", e => { if (!e.target.closest(".wr-tools")) e.stopPropagation(); });
  if (kept) row.put(kept);

  return {
    // the view goes out of sight (Ask Claude's drawer)
    rest: () => row.area.blur(),
    // words to check before they go (Ask Claude's, dictated while Claude is still on the last request), after those
    // written there already
    put(words) { row.put([row.area.value.trimEnd(), words].filter(Boolean).join(" ")); },
    // Hidden while a question or a permission is what the session waits on (its answers are the footer's); the
    // words written stay in it
    shown(visible) {
      row.refresh();
      if (bar.hidden !== visible) return;
      const end = atEnd();
      bar.hidden = !visible;
      if (visible) row.fit();      // words put in it meanwhile had no height to measure
      if (end) toEnd();
    },
    hint: row.hint,
    tools: row.tools,       // the view's buttons inside the field (writerow.js)
  };
}

// What a session's buttons do, on its tile (sessions.js) and in its own view (detail.js): one request each
// (protocol.md › Sessions), Answer opening the sheet to dictate into it.
import { ask, esc, post, store } from "./api.js";
import { compose } from "./compose.js";
import { icon } from "./icons.js";
import { KIND_SAID, openPermission } from "./permission.js";

// A question with choices (AskUserQuestion) that Companion can't answer (the hook stopped waiting, or you were in its
// window): only the terminal shows it, as Claude Code writes it nowhere until answered. Otherwise question.js has it.
// A state, not something to do here: grey and in brackets, as Claude Code's own notes ([Request interrupted by user]).
export const ASKS = "[Claude asks you something in its terminal]";

// Allow for this session (#4980), a Tasks run's third answer where its ask names a kind (permission.session, Tasks'
// #4956): the same kind goes through for the rest of the session without asking. In a session's view beside Allow
// on a short command shown whole, kindLine above them saying what it lets through, as the desktop's card does; a
// request that needs Review has it in its box (permission.js). A tile has no room for that line: its button is the
// icon alone and opens the box (sessionReview), where the line is, so nothing is allowed unread.
export const kindLine = p => p.session ? `<div class="pkind">${esc(KIND_SAID + p.session)}</div>` : "";
export const sessionButton = p => p.session
  ? `<button class="pill" data-act="session" data-request="${esc(p.request)}">${icon("check-check", 16, 2.2)}This session</button>` : "";
export const sessionReview = (p, id) => p.session
  ? `<button class="pill only" data-act="review" data-id="${esc(id)}" aria-label="Allow for this session">${icon("check-check", 16, 2.2)}</button>` : "";

export async function act(id, what, button = null) {
  const s = store.state?.sessions.find(x => x.id === id);
  if (what === "answer") return compose(id);
  if (what === "review") return openPermission(id);      // the request whole, its Allow after it
  const name = s?.name || s?.project || "the session";
  // a Tasks run (#3919) has no window: Stop ends its turn there
  const how = s?.run ? "Its turn in Tasks ends." : "Esc in its window.";
  if (what === "stop" && !await ask("Stop", `Stop what ${name} is doing? ${how}`, "Stop")) return;
  // Ending a finished session (signed off with ✅) asks nothing: its work is done; one still going asks first
  if (what === "close" && !s?.done && !await ask("End", `End ${name}? Its window closes on the computer.`, "End", true)) return;
  if (button) button.disabled = true;
  // An answer names the request its button was drawn with, not the state's: a tile isn't redrawn while an Answer is
  // held, and the newer request may be one that needs Review (#4777)
  const body = ["allow", "session", "deny"].includes(what) ? { request: button?.dataset.request } : undefined;
  const ok = await post(`/api/sessions/${encodeURIComponent(id)}/${what}`, body);
  if (button) button.disabled = false;
  return ok;
}

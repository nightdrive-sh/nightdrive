// A code block's copy button (markdown.js puts one on each, as Tasks' ClaudeReply does, #4177): a tap copies the
// block's text and the button shows a check for a moment. One listener for the whole page, so a view drawn again
// keeps it; capture, so a panel's own click handler (question.js takes any button in it) never sees the tap.
import { toast } from "./api.js";
import { icon } from "./icons.js";

const DONE_MS = 1500;

export function copyButton() {
  return `<button class="copy" type="button" aria-label="Copy">${icon("copy", 15)}</button>`;
}

// The clipboard API where the page may use it (https, 127.0.0.1); otherwise a selected textarea and execCommand,
// which a web view without the API still has
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const t = document.createElement("textarea");
    t.value = text;
    t.setAttribute("readonly", "");
    t.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.append(t);
    t.select();
    t.setSelectionRange(0, text.length);      // iOS selects nothing of a readonly field with select() alone
    const ok = document.execCommand("copy");
    t.remove();
    return ok;
  }
}

document.addEventListener("click", async e => {
  const b = e.target.closest(".pre > .copy");
  if (!b) return;
  e.stopPropagation();
  e.preventDefault();
  const ok = await copyText(b.parentElement.querySelector("pre").textContent);
  if (!ok) return toast("Couldn't copy", true);
  b.innerHTML = icon("check", 15, 2.4);
  b.classList.add("done");
  setTimeout(() => { b.innerHTML = icon("copy", 15); b.classList.remove("done"); }, DONE_MS);
}, true);

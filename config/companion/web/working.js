// Web kit: ClaudeWorking (config/companion/kit/README.md)
// "Working" with a turning mark while Claude's turn runs, the conversation's last line as on the desktop (kit/ClaudeWorking.qml
// in ClaudeThread, #5765): beside the log and not in it, over the field, so it stays in sight while you read back
// and the log's lines are drawn anew without it. For a session's view (detail.js) and a task's or a project manager's
// conversation (taskthread.js).
import { glyph } from "./glyph.js";

// Puts the line after el (the log's box, toend.js); returns show(on)
export function workingLine(el) {
  const line = document.createElement("div");
  line.className = "cworking";
  line.setAttribute("role", "status");
  line.hidden = true;
  line.innerHTML = `${glyph("loader-circle", "turn")}<span>Working</span>`;
  el.after(line);
  return on => { if (line.hidden === !!on) line.hidden = !on; };
}

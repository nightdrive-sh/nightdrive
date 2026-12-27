// Web kit: ClaudeWorking (config/companion/kit/README.md)
// "Working" with a turning mark while Claude's turn runs, a conversation's last line (#5765). Part of the log since
// #6131, under its last message and scrolled with it: over the field it took a row of a phone's screen also while you
// read back (Stop in the field still says so there). A view adds it at the end of what it writes in its log, so the
// scroll is kept through it as through any line (toend.js). For a session's view (detail.js) and a task's or a project
// manager's conversation (taskthread.js); Ask Claude's has its own (ask.js).
import { glyph } from "./glyph.js";

export const workingHTML = () => `<div class="cworking" role="status">${glyph("loader-circle", "turn")}<span>Working</span></div>`;

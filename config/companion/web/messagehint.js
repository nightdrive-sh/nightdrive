// What an empty message field says, in the desktop's words (plugins/tasks/app: PmPane.qml, Thread.qml). One rule for
// every field to Claude, so a conversation says the same wherever it is opened: a project manager's in the Tasks view
// (taskthread.js) and from Sessions (detail.js), a task's, any session's and Ask Claude's (#6027).
// pm: a project manager's; started: it has a session already; done: its task is done, which writing opens again
export function messageHint({ pm = false, started = true, done = false } = {}) {
  if (pm) return started ? "Message the Project Manager…" : "Message it: starts the Project Manager…";
  if (done) return "Message Claude: opens the task again…";
  return started ? "Message Claude…" : "Message Claude: starts the session…";
}

// The Inbox view's data (#4075, protocol.md › Inbox): GET /api/inbox, /api/inbox/ID, POST …/read|unread|archive|
// unarchive. In Nightdrive's iOS app the app answers them itself, from its own copy of the inbox synced through the Hub,
// so a message opens with the computer off; in a browser the computer answers them through the `inbox` command. Either
// way the same JSON, message.json's own fields, so this file doesn't know which. A button (press) is the computer's
// alone: the app passes it on, and says it isn't on when it isn't.
import { store } from "./api.js";

export const data = { messages: [], total: 0, unread: 0, version: "", sync: null, source: "", error: "", loaded: false };
const listeners = [];
export function onInbox(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(data); };

// An answer that isn't 2xx throws an Error with its words (e.status: 503 is the computer off, in the app)
async function call(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: JSON.stringify(body) });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(answer.error || `It didn't work (${r.status})`);
    e.status = r.status;
    throw e;
  }
  return answer;
}

export async function load() {
  try {
    const got = await call(`/api/inbox${data.version ? `?since=${encodeURIComponent(data.version)}` : ""}`);
    if (!got.same) Object.assign(data, { messages: got.messages || [], total: got.total || 0, unread: got.unread || 0 });
    Object.assign(data, { version: got.version || "", sync: got.sync || null, source: got.source || "", error: "",
                          loaded: true });
  } catch (e) {
    data.error = e.message || "No answer";
  }
  changed();
}

// The next look reads it all again: a change made here made it newer
const stale = () => { data.version = ""; };

export const readMessage = id => call(`/api/inbox/${encodeURIComponent(id)}`);

// read, unread, archive, unarchive: the row changes here at once, the list is read again after
export async function mark(id, what) {
  await call(`/api/inbox/${encodeURIComponent(id)}/${what}`, {});
  stale();
  const row = data.messages.find(m => m.id === id);
  if (what === "archive") data.messages = data.messages.filter(m => m.id !== id);
  else if (what !== "unarchive" && row) row.read = what === "read" ? row.read || true : null;
  data.unread = data.messages.filter(m => !m.read).length;
  changed();
}

// A button on the computer: {which: N | "session", yes, target} → what it did (press.py's answer)
export const press = (id, body) => call(`/api/inbox/${encodeURIComponent(id)}/press`, body);

// The computer this page is the companion of (the state's, kept while it is off: off.js)
const here = () => store.state?.host || "";

// The computer it was left on, when not this page's (the Hub brings every computer's, #3513): its buttons that act on
// that computer work there alone (press.py's LOCAL), as the window's query.elsewhere
export function elsewhere(m) {
  const host = m?.host || "";
  return host && here() && host !== here() ? host : "";
}
export const LOCAL = ["open", "run", "session", "try", "land"];

// "/home/me/x" → "~/x": the window's label has the computer's home; the page knows only the usual places
const tilde = dir => String(dir || "?").replace(/^\/(home|Users)\/[^/]+/, "~");

// The sender's lines, as the window's (config/inbox/sender.py's label, query.py's short_label and decorate): the long
// one under a message's title, the short one in the list, each with " · laptop" when it was left elsewhere
export function senderLabel(m) {
  const s = m?.from || {}, on = elsewhere(m) ? ` · ${elsewhere(m)}` : "";
  if (s.kind === "claude") {
    const parts = [s.name || `Claude ${String(s.session || "").slice(0, 8)}`, s.project];
    if (s.account && s.account !== "default") parts.push(s.account);
    return parts.filter(Boolean).join(" · ") + on;
  }
  if (s.kind === "app") return (s.app || "an app") + on;
  return `a command in ${tilde(s.dir)}` + on;
}

export function senderShort(m) {
  const s = m?.from || {}, on = elsewhere(m) ? ` · ${elsewhere(m)}` : "";
  if (s.kind === "claude") {
    const name = s.name || `Claude ${String(s.session || "").slice(0, 8)}`;
    return (s.name ? name : `${name} · ${s.project || "?"}`) + on;
  }
  if (s.kind === "app") return (s.app || "An app") + on;
  return `A command in ${tilde(s.dir)}` + on;
}

// A run button's command as one line, quoted as a shell needs it (the computer's show gives `line`: Python's
// shlex.join, which this follows for the app's copy)
export function commandLine(a) {
  if (a.line) return a.line;
  return (a.argv || []).map(w => /^[\w@%+=:,./-]+$/.test(w) ? w : `'${String(w).replace(/'/g, `'"'"'`)}'`).join(" ");
}

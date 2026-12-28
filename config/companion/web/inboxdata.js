// The Inbox view's data (#4075, protocol.md › Inbox): GET /api/inbox, /api/inbox/ID, POST …/read|unread|archive|
// unarchive. In Nightdrive's iOS app the app answers them itself, from its own copy of the inbox synced through the Hub,
// so a message opens with the computer off; in a browser the computer answers them through the `inbox` command. Either
// way the same JSON, message.json's own fields, so this file doesn't know which. A button (press) is the computer's
// alone: the app passes it on, and says it isn't on when it isn't.
import { store } from "./api.js";
import { holder } from "./synchold.js";

// scope: the list asked for, the sidebar's Archive and the search's words (#4256); unread is always the inbox's.
// archived, query: what the answer says it is. An answerer that doesn't know them (an iOS app from before #4256) says
// neither: its archive is then unknown (noArchive) and the search is the page's own over the rows (shownRows)
export const data = { messages: [], total: 0, unread: 0, version: "", sync: null, source: "", error: "", loaded: false,
                      scope: { archived: false, query: "" }, archived: false, query: "", noArchive: false };
const listeners = [];
export function onInbox(fn) { listeners.push(fn); }
const changed = () => { for (const fn of listeners) fn(data); };

// An answer that isn't 2xx throws an Error with its words (e.status: 503 is the computer off, in the app)
// ms: a press gives up after it, so its button doesn't turn for ever on a connection that hangs (#6199)
const PRESS_MS = 180000;       // past the computer's own longest wait, a landing's (inbox.py LAND_TIMEOUT)
async function call(path, body, ms = 0) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Companion": "1" }, body: JSON.stringify(body),
    signal: ms && AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined })
    .catch(e => { throw e.name === "TimeoutError" ? new Error("No answer from the computer") : e; });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(answer.error || `It didn't work (${r.status})`);
    e.status = r.status;
    throw e;
  }
  return answer;
}

// Read or archived here: out of the Today view at once, though the computer may hear of it later: its id → when
// (todaydesk.js, #6026)
export const seenHere = new Map();

let asked = 0;      // the newest look: an older one's answer, for a scope left meanwhile, is dropped
const held = holder();   // the app's copy half way through its sync isn't drawn (synchold.js, #5239)

// The list (scope: another one to show, else the one shown); the home's card looks with none
export async function load(scope) {
  if (scope) {
    const query = String(scope.query ?? data.scope.query).trim().replace(/\s+/g, " ");
    const archived = !!(scope.archived ?? data.scope.archived);
    if (query !== data.scope.query || archived !== data.scope.archived) data.version = "";
    data.scope = { archived, query };
  }
  const mine = ++asked, came = Date.now(), { archived, query } = data.scope;
  const params = new URLSearchParams();
  if (data.version) params.set("since", data.version);
  if (archived) params.set("archived", "1");
  if (query) params.set("q", query);
  try {
    const got = await call(`/api/inbox${params.size ? `?${params}` : ""}`);
    if (mine !== asked) return;
    if (held(got, data)) {
      data.sync = got.sync;
      return changed();
    }
    if (!got.same) {
      Object.assign(data, { messages: got.messages || [], total: got.total || 0, unread: got.unread || 0,
                            archived: got.archived === true, query: typeof got.query === "string" ? got.query : "" });
      // unread again since: updated, or marked so elsewhere
      if (!data.archived) for (const m of data.messages) if (!m.read && seenHere.get(m.id) < came) seenHere.delete(m.id);
      data.noArchive = archived && !data.archived;
      if (data.noArchive) data.messages = [];
    }
    Object.assign(data, { version: got.version || "", sync: got.sync || null, source: got.source || "", error: "",
                          loaded: true });
  } catch (e) {
    if (mine !== asked) return;
    data.error = e.message || "No answer";
  }
  changed();
}

// What a sender's words are, for the page's own search (the window's query.py has the message's text too)
const hay = m => [m.title, senderLabel(m), m.task ? `#${m.task}` : ""].join(" ").toLowerCase();

// The rows the view shows: Unread is the inbox's unread ones, and the one open stays among them once read, as the
// window's does until it looks again; the search is the page's own when the answerer didn't search
export function shownRows(view, openId) {
  let rows = data.messages;
  if (view === "unread") rows = rows.filter(m => !m.read || m.id === openId);
  const words = data.scope.query.toLowerCase().split(" ").filter(Boolean);
  if (words.length && data.query !== data.scope.query) rows = rows.filter(m => words.every(w => hay(m).includes(w)));
  return rows;
}

// The next look reads it all again: a change made here made it newer
const stale = () => { data.version = ""; };

export const readMessage = id => call(`/api/inbox/${encodeURIComponent(id)}`);

// read, unread, archive, unarchive: the row changes here at once, the list is read again after. The inbox's unread
// count follows by what changed, as the rows shown may be the archive's or a search's
export async function mark(id, what) {
  await call(`/api/inbox/${encodeURIComponent(id)}/${what}`, {});
  if (what === "read" || what === "archive") seenHere.set(id, Date.now()); else if (what === "unread") seenHere.delete(id);
  stale();
  const row = data.messages.find(m => m.id === id);
  const unreadRow = row && !row.read, inbox = !data.scope.archived;
  if (what === "archive" && inbox) {
    data.messages = data.messages.filter(m => m.id !== id);
    if (unreadRow) data.unread--;
  } else if (what === "unarchive" && !inbox) {
    data.messages = data.messages.filter(m => m.id !== id);
    if (unreadRow) data.unread++;
  } else if ((what === "read" || what === "unread") && row) {
    row.read = what === "read" ? row.read || true : null;
    if (inbox && unreadRow !== !row.read) data.unread += row.read ? -1 : 1;
  }
  data.unread = Math.max(0, data.unread);
  changed();
}

// A button on the computer: {which: N | "session", yes, target, seen} → what it did (press.py's answer)
export const press = (id, body) => call(`/api/inbox/${encodeURIComponent(id)}/press`, body, PRESS_MS);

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

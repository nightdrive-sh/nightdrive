// What the Today view shows (#6026), without the page: the desktop's parts in its order (plugins/today/app/Store.qml), their
// rows, counts and words, from the computer's review (GET /api/today: plugins/today/lib/gather.py's rules) or, with the
// computer off or without its Today plugin, from the page's own copies by the same rules. Pure, so todayparts_test.py runs
// it in node and holds those rules, and the words of what the day has, to gather.py's own.

// Store.qml's sections: names, icons and order. none: a part looked at alone with nothing in it
export const PARTS = [
  { key: "events", name: "Calendar", glyph: "calendar", none: "No events today" },
  { key: "tasks", name: "Tasks", glyph: "list-checks", none: "Nothing due today" },
  { key: "needs", name: "Needs you", glyph: "hand", none: "Nothing waits for you" },
  { key: "quick", name: "Quick tasks", glyph: "zap", none: "Nothing to come back to" },
  { key: "suggest", name: "Claude suggests", glyph: "sparkles", none: "Nothing to suggest" },
  { key: "mail", name: "Mail", glyph: "mail", none: "No unread mail" },
  { key: "inbox", name: "Inbox", glyph: "mailbox", none: "Nothing new in Inbox" },
  { key: "sessions", name: "Sessions", glyph: "bot", none: "No session waits for you" },
];
const NEWEST = 8;       // gather.py's INBOX_MAX: the rest is Inbox's own to show

// --- the page's own copies, as gather.py makes the same parts ---------------------------------------------------------

const state = t => t.plan_ready ? "plan" : t.ready ? "ready" : t.waiting ? "waiting" : "";
const ORDER = { waiting: 0, plan: 1, ready: 2 };

// The tasks (taskstatus.js model: Tasks' rows) due by today, and what waits for the user among them all, each once
export function ownTasks(m, Status, Order) {
  // (one ticked in the Tasks view is still open to its Status.js there, till that view changes: taskstatus.js row)
  const left = rows => rows.filter(t => !(t.shownDone ?? t.done)).sort(Order.byDue), now = m.now;
  const needs = t => Status.later(t, now) ? "" : state(t);
  const row = t => ({ id: t.id, number: t.number, title: t.title, due: t.due || "", overdue: t.overdue, list: t.list });
  return { tasks: left(Status.current(m.rows, m.lists)).filter(t => t.due && t.due.slice(0, 10) <= m.today && !needs(t)).map(row),
           needs: left(m.rows).filter(needs).map(t => ({ ...row(t), state: needs(t), why: t.waiting || "" }))
             .sort((a, b) => ORDER[a.state] - ORDER[b.state]) };
}

export function ownInbox(messages, sender) {
  const unread = messages.filter(m => !m.read);
  return { unread: unread.length, messages: unread.slice(0, NEWEST).map(m => ({ id: m.id, title: m.title, at: m.at, from: sender(m) })) };
}

export const ownQuick = rows => rows.map(r => ({ id: r.id, kind: r.kind, title: r.title, icon: r.icon,
  source: r.kind === "step" && r.task ? `#${r.task.number} ${r.task.title}` : r.app }));

// The state's sessions by the bar's own words for them (SessionsSignals.js status), those at work left out
const RANK = { asking: 0, waiting: 1, done: 2 };
export const ownSessions = list => list.filter(s => s.state !== "working" || s.asks)
  .map(s => ({ id: s.id, name: s.name || s.project, window: s.id, task: s.task || 0,
               status: s.state === "permission" || s.question || s.asks ? "asking" : s.done ? "done" : "waiting" }))
  .sort((a, b) => RANK[a.status] - RANK[b.status]);

// --- what was changed here since ------------------------------------------------------------------------------------------

// The computer's review with the tasks ticked and moved here as they are now (edited: taskdata.js, their uids; own: ownTasks):
// the app's change reaches the computer through the Hub, some time after. gone: messages read or archived here
export function changed(review, own, edited, gone) {
  const swap = (rows, mine, place) => {
    const out = rows.filter(t => !edited.has(t.id));
    for (const t of mine.filter(t => edited.has(t.id))) {
      const i = out.findIndex(o => place(o) > place(t));
      out.splice(i < 0 ? out.length : i, 0, t);
    }
    return out;
  };
  const messages = review.inbox.messages.filter(m => !gone.has(m.id));
  return { ...review, tasks: swap(review.tasks, own.tasks, t => t.due || "9"), needs: swap(review.needs, own.needs, t => String(ORDER[t.state])),
           inbox: { unread: Math.max(0, review.inbox.unread - (review.inbox.messages.length - messages.length)), messages } };
}

// Whether the review has a change made here already: the task is in it as the page's own copy has it (the same part, due
// and state), or in neither. One that couldn't read the tasks says nothing of them
export function has(review, own, uid) {
  if (review.errors?.tasks || review.errors?.needs) return false;
  const among = r => JSON.stringify(["tasks", "needs"].map(k => r[k].filter(t => t.id === uid).map(t => [t.due || "", t.state || ""])));
  return among(review) === among(own);
}

// --- the day ----------------------------------------------------------------------------------------------------------------

// Every part there is: { key, name, glyph, none, rows, count, total, error }. count: gather.py's counts; total: with those its
// rows leave out. day: todaydata.js's; review: any of the parts, one left out isn't there. A task suggested that was done
// or put on today since isn't suggested any more (taken: its number → whether so).
// noEvents: why the events couldn't be read
export function parts(day, review, taken = () => false, noEvents = "") {
  const from = {
    events: day ? { rows: day.today } : noEvents && { rows: [] },
    tasks: review.tasks && { rows: review.tasks },
    needs: review.needs && { rows: review.needs },
    quick: review.quick && { rows: review.quick },
    suggest: review.suggestions && { rows: review.suggestions.filter(s => !taken(s.task)) },
    mail: review.mail && { rows: review.mail.threads, total: review.mail.total },
    inbox: review.inbox && { rows: review.inbox.messages, total: review.inbox.unread },
    sessions: review.sessions && { rows: review.sessions, count: review.sessions.filter(s => s.status !== "done").length },
  };
  const sources = review.sources, errors = review.errors || {};
  return PARTS.filter(p => from[p.key] && (p.key === "events" || p.key === "suggest" || !sources || sources.includes(p.key))).map(p => {
    const { rows, total = rows.length, count = total } = from[p.key];
    return { ...p, rows, total, count, error: p.key === "events" ? noEvents : errors[p.key] || "" };
  });
}

// "5 tasks · 2 unread": gather.py's summary, "" for a day with nothing
const WORDS = { events: ["event", "events"], tasks: ["task", "tasks"], needs: ["needs you", "need you"], quick: ["quick task", "quick tasks"],
                mail: ["unread", "unread"], inbox: ["in Inbox", "in Inbox"], sessions: ["session waiting", "sessions waiting"] };
const UNREAD = { events: "calendar", needs: "tasks", quick: "tasks", inbox: "Inbox" };
export function words(list) {
  const out = list.filter(p => WORDS[p.key] && p.count).map(p => `${p.count} ${WORDS[p.key][p.count === 1 ? 0 : 1]}`);
  const failed = [...new Set(list.filter(p => p.error).map(p => UNREAD[p.key] || p.key))];
  if (failed.length) out.push(`${out.length ? "couldn't" : "Couldn't"} read ${failed.join(", ")}`);
  return out.join(" · ");
}

// Where a task can be moved to: the desktop's w (shell.qml), and today for one that isn't due today
export function days(due, today, addDays) {
  const [y, m, d] = today.split("-").map(Number), monday = (7 - new Date(y, m - 1, d).getDay()) % 7 + 1;
  const to = [["Today", today, "on today"], ["Tomorrow", addDays(today, 1), "moved to tomorrow"],
              ["Next Monday", addDays(today, monday), "moved to next Monday"], ["In a week", addDays(today, 7), "moved a week on"],
              ["No due", "", "without a due"]];
  return to.filter(([, day]) => day !== (due || "").slice(0, 10)).map(([name, day, said]) => ({ name, day, said }));
}

# Companion's protocol

What the web app (`web/`) and the server (`bin/companion run`) say to each other. The apps that come later (Mail, Deck,
a terminal) get their own sections here, over the same server.

## Access

The server listens on `127.0.0.1:8747` and lets only tailscaled (root) connect: the owner of a connection's other end
comes from the kernel's table of TCP sockets, and one already closed is refused. `tailscale serve` puts it on the
tailnet over HTTPS (`https://<machine>.<tailnet>.ts.net:8443`), which adding it to the home screen needs. tailscale serve
drops a `Tailscale-User-Login` the device sent and sets its own; the server answers only the machine's own Tailscale
user's. A request without one (a tagged device, Funnel) is refused. No other user of the computer, and no web page in a
browser on it, reaches the API (`lib/access.py`).

Until 12.2026 serve pointed to a Unix socket, `$XDG_RUNTIME_DIR/nightdrive/companion.sock`; with one in its config,
Tailscale lets only root change serve, Ferry's entry included. The server moves the entry to the port as it starts
(`lib/tailserve.py`), and answers on the socket too only while Tailscale wants root for that.

An open `GET /api/events` is a device connected: its `X-Forwarded-For` (set by tailscale serve) and `tailscale whois`
name the device for the signal bus, `companion.connected` / `.disconnected` after 2 minutes without one
(`lib/devices.py`).

The demo (`companion demo`) is on `127.0.0.1:8746`, answers only that Host, and does nothing on the desktop.

Pages carry a Content-Security-Policy of their own files only (and the five map services of [Maps](#maps)), and can't be framed.

Every `POST` needs the header `X-Companion: 1`: a web page elsewhere can't send one without asking first (CORS), and the
server never says yes, so a page open in a browser here can't press the buttons.

## State

`GET /api/state` → the whole state; `GET /api/events` → the same as Server-Sent Events, an `event: state` with the whole
state each time something changes, and an `event: ping` every 15 s while nothing does: the page opens the stream again
when it hears nothing for 40 s (iOS can leave a dropped connection silent).

```json
{
  "host": "nightdrive-pc",
  "demo": false,
  "theme": { "primary": "#c071eb", "accent": "#e0bff2", "...": "Theme.qml's roles" },
  "usage": { "windows": [{ "key": "session", "percent": 62, "resetsAt": "2026-11-17T15:40:00Z" }] },
  "sessions": [{
    "id": "0x5d1f2a40",          // the session's window (hyprctl address)
    "project": "nightdrive",     // its folder's name
    "dir": "/home/me/dotfiles",
    "topic": "Companion proto",  // from the window's title
    "name": "Companion proto",   // its own name (/rename), else the topic: the tile's title, the project under it
    "state": "permission",       // permission | waiting | working
    "background": "Waiting for an agent",   // only a working run whose turn is over: it goes on once that ends
    "wants": true,               // finished or stopped to ask while you were elsewhere
    "done": false,               // its last reply signs off with ✅, as the bottom bar's green check (never a PM's)
    "pm": false,                 // a project manager's session ("Project Manager", "PM"): first, with the robot
    "started": 1794868000,       // epoch seconds
    "since": 1794869200,         // when its status last changed: how long it has worked on this turn, or waited
    "last": "Bash: npm test",    // its last tool call, or the start of its last text (the question it asks)
    "asks": "input needed",      // it waits for you in its terminal (AskUserQuestion); else ""
    "question": {                // only while Companion can answer that question (claude-notify waits for it)
      "request": "Qa81Qz",
      "questions": [{ "question": "Which order?", "header": "Order", "multiSelect": false,
                      "options": [{ "label": "Newest reply", "description": "A thread moves up when…" }] }]
    },
    "permission": {              // only while state is permission
      "tool": "Bash", "what": "nightdrive sandbox check", "request": "Xa81Qz", "allow": true,
      "review": false,           // true: Allow only after GET …/permission has shown it whole (below)
      "session": "Bash: tasks edit …"   // a Tasks run's only, where its ask has Allow for this session: what it lets through
    }
  }],
  // A Tasks run (Do task, tasks_run, a project's PM in Tasks) has no window: its id is "run-<session id>", with
  // "run": true and "task": its number (0 for a PM, which is pm, its project the list's name). Below. A run inside a
  // task whose own finished run is hidden meanwhile (as in the bottom bar) has "parentTask" and "parentTitle": that
  // task, which its tile names "in #N" after its name.
  "sessionsKnown": true,          // false until the computer could read them once: an empty list isn't "no sessions" then.
                                  // A later read that fails leaves the sessions as they were (lib/sessionscan.py)
  "active": { "session": "0x5d1f2a40", "name": "nightdrive", "detail": "Companion proto" },  // the window with the keyboard
  "presence": { "away": false, "why": "", "set": false },  // below
  "actions": [null, { "label": "Lock", "icon": "lock", "preset": "lock" }, null, null, null, null],
  "plugins": ["calendar", "deck", "forge"],  // which of the home's tiles' apps the computer has: a tile without its app isn't drawn
  "home": { "phone": ["tasks", "today", "reader", "deck"], "sizes": { "phone": { "reader": "4x2" } } },  // the home's tiles' order and sizes, below
  "region": {"name": "Finland", "time": "H:mm"},  // Settings › Region (regions.json's time pattern: H HH h hh mm AP):
                                  // every time the page writes is in it, not the browser's locale (web/region.js)
  "deck": { "running": true, "playing": true, "title": "Blue Eyes", … },  // what Deck plays, below (§ Deck)
  "ask": { "id": "0f8f…", "size": 18342, "running": false, "prompt": "Play some jazz", "status": "done", … },  // § Ask Claude
  "web": "3fa2c91d"              // a stamp of web/'s files: when it changes, the page offers to reload
}
```

An answer names the `request` it was shown: when the session asks something else by then, it is refused, and the
hook (which gets `allow|deny REQUEST` in `<window>.answer`) ignores one for another request. When `what` is all it
allows (a short command, as the desktop notification has it: `hypr/scripts/claude-notify`), the page shows it and Allow
beside it. Anything else (an edit, a write, an MCP tool, a long command or one with more set) has `review`: the hook left
its whole input in `<window>.input`, and the page shows it with `GET /api/sessions/ID/permission` before offering Allow
(`lib/permission.py`). An input over 200,000 characters isn't left: `allow` is false, only Deny, and the terminal has it.

A question with choices (AskUserQuestion) reaches the same hook as a permission request, which leaves `<window>.ask`
(the `question` above) and waits for `answer REQUEST {"question": "answer", …}` in `<window>.answer`; it hands that to
Claude Code as the terminal would, and the terminal's question closes. An answer is a choice's `label`, several joined
with `", "` (`multiSelect`; the page sends `None of these` when none is picked), or words of your own (the terminal's *Type something*), after them. The hook follows Claude
Code's record of the session (`<config dir>/sessions/<pid>.json`): it waits while the question or request is open in the
terminal, up to a day (link.sh gives the hook that timeout), and stops within a second when it is answered anywhere or
the session ends, taking `question` (or `permission`) with it. Without that record (an older Claude Code) it waits 590 s
and stops when its window gets the keyboard (unless `presence` is away, below): then `question` goes and `asks` stays,
answered in the terminal.

`presence` says whether you are at the computer: away (`why`) when it is `locked`, `idle` (no input for 5 minutes,
from logind's idle hint, which hypridle sets) or you `set` it. Away, a tap on a tile opens the session's view on the
page instead of bringing its window up. `POST /api/presence` `{ "away": true }` sets it (`set` is true): it holds until
the computer's own view changes (locked, idle, in use again), then that counts again (`lib/presence.py`). While a page
has the event stream open, the server also keeps it in `$XDG_RUNTIME_DIR/nightdrive/presence.json`
(`{"away", "why", "pid", "start"}`, written when it changes, removed when no page watches): away, `claude-notify` waits
for the page's answer even when the session's window has the keyboard. It trusts the file only while that process
(`pid` with its start time from `/proc`) runs.

`home` has the order the home's tiles were put in by hand (`web/homeedit.js`), for each kind of device it was done on:
`phone`, `pad` (the device's own size, not the window's). `POST /api/home/phone` `{ "order": ["reader", "deck", …] }`
sets one: tiles' ids, each once, at most 64 (else 400). It is kept in the shared settings (`settings/companion.json`,
`lib/homeorder.py`). A tile it doesn't name goes last; one it names that isn't drawn now keeps its place. The page keeps
an order the computer hasn't taken yet and sends it once it answers.

`home.sizes` has the sizes tiles were given (`web/homesize.js`, #5960), `{ kind: { tile: size } }`, a size `1x1`, `2x1`,
`4x1`, `4x2`, `4x3` or (Tasks and Today) `4x6` in cells; there only once a tile has one, and without any the home is laid out as before them. The
same `POST` takes them as `sizes`, the kind's whole; without it those there are stay. An app's content at each size is
`web/tilefaces.js` (Now playing's `web/tiledeck.js`); a tile without one stops at `2x1`.
Before that content comes (`web/tilewait.js`, #6089) the tile has its icon and name where they will be, and what it last
showed that day, kept in `localStorage`, else a spinner; without an answer in 12 s, or with nothing to list, a few words.

## Sessions

`GET /api/sessions/ID/permission` → its permission request whole: the `permission` above with `fields`, every key of
the tool's input in its order, `[{ "key": "new_string", "text": "…", "hidden": 0 }]`. A value is text as it is (a string)
or JSON, nothing cut; a character that wouldn't show (a bidi override, a zero-width or odd space, a control) is written
`⟨U+202E⟩`, and `hidden` counts them. 404 when it no longer asks, or its input wasn't left.

`GET /api/sessions/ID/log` → what the session said and did lately, oldest first, from its transcript (the page's view
of one session): `[{ "role": "user" | "assistant", "kind": "text" | "tool", "text": "…", "status": "…" }]`, at most 60, a
text up to 6000 characters. Tool results and thinking are left out, but a tool line has `status` from its result:
`error` (it failed), `denied` (you or a safety check said no), `running` (no result yet); none when it went through. A
tool's `text` is named to read: `Dashboard: log add` for `mcp__claude_ai_Dashboard__log_add`, `Inbox: update` for
`mcp__nightdrive__inbox_update`, a command without its leading `cd …&&`. `last` uses the same names.

| Request | Body | Does |
| --- | --- | --- |
| `POST /api/sessions/ID/allow` | `{ "request": "…" }` | Answers its permission request Allow (refused when `allow` is false; with `review`, the page sends it only from the request shown whole) |
| `POST /api/sessions/ID/session` | `{ "request": "…" }` | Answers it Allow for this session (a Tasks run's, refused without `session` or when `allow` is false) |
| `POST /api/sessions/ID/deny` | `{ "request": "…" }` | Answers it Deny |
| `POST /api/sessions/ID/reply` | `{ "request": "…", "answers": { "Which order?": "Newest reply" } }` | Answers its `question`: every question, by its text |
| `POST /api/sessions/ID/send` | `{ "text": "…", "submit": true, "id": "…" }` | Types the text in its prompt; `submit` presses Enter, refused (an error, nothing typed) when its input line has a draft of the user's that Enter would send too, or doesn't show (read in kitty only). `id` (8–64 letters, digits, `-`) is the message's own: asked again with it, one that went isn't typed again (`lib/sends.py`). Answers `{ "ok": true, "how" }`: `taken` when Claude Code was seen to take it, `typed` when that can't be seen |
| `POST /api/sessions/ID/stop` | | Esc in its window: stops what it does |
| `POST /api/sessions/ID/focus` | | Brings its window up on the desktop |
| `POST /api/sessions/ID/close` | | Closes its window (⌘W): the session ends, its conversation kept |
| `POST /api/sessions/new` | `{ "text": "…" }` | A new session in ~/Projects, the text as its first prompt |
| `POST /api/send` | `{ "text": "…", "submit": false }` | Types the text in the window that has the keyboard; `"submit": "session"` presses Enter only when that window is a session's |
| `POST /api/pictures` | `{ to, name, data }` | `{ name, path, image }`: a picture to go with a message (#4793; `data` its bytes in base64, at most 8 MB; `name`'s suffix a picture's), kept where the desktop keeps one pasted into its field: `to` `"task:N"` or `"session:ID"` of task N's run into the task's attachments, a project manager's run (or `"pm:LIST"`, its page in the Tasks view) into Tasks' pasted folder for its project (both `tasks paste`), a terminal's session and `"ask"` into Companion's own folder (`~/.local/state/nightdrive/companion/pictures/`, yours alone, kept 30 days). The message then names each by its path on a line of its own, `[Image: /…/IMG_1234.jpg]`, as the desktop's does, and Claude reads it there; Ask Claude's request takes the paths as `attach` instead. The page sends each before the words, a photo scaled as a new task's (`web/msgpics.js`) |
| `GET /api/named/ID?of=WHERE` | | A picture Claude names by its path in a conversation (`lib/namedpics.py`, #6024), a small one for the thread, `&big=1` for the whole screen: WebP that ImageMagick makes of it (without it a PNG, JPEG, GIF or WebP as it is); 404 for anything else |
| `GET /api/named?of=ask:ID` | | `{ pictures: [{ path, name, url }] }`: those a conversation names that are there, for Ask Claude's, whose answers the page puts together itself |

A line of Claude's in a session's, a task's or a project manager's conversation that names pictures has `pics`,
`[{ name, url }]`, and so has a question in the state's `question.questions`; none while there is none on the computer. What counts is the
desktop's rule (`config/quickshell/kit/NamedPictures.js`). `WHERE` is `session:ID`, `task:N`, `pm:LIST` or `ask:ID`. The page sends the
`url` it got, never a path: `ID` is looked up among the paths Claude's own words in that conversation name, and the
file opens only as a plain file with no symlink or `..` on its way, whose first bytes are a PNG's, JPEG's, GIF's, WebP's or
BMP's (no SVG, which may draw other files into itself), at most 40 MB.

A line of your own there whose message has pictures (`[Image: /path]`) has `pics` too, `[{ path, name, url, w, h }]`
(#6091): those still on the computer, `w` and `h` their size as shown (left out when their bytes don't say), so the
page keeps their place before they load (`web/sentpics.js`); one missing stays a chip with its name. `path` is the
mark's own, to tell which is which. Ask Claude's request has them in `GET /api/ask`: `pic` `{ url, w, h }` in each of its `attachments`.

`ID` must be a session's window from the state: no other window is typed into. A Tasks run's `send` keeps its
pictures' `[Image: …]` lines as lines; a terminal gets the message on one line, as dictation's.

A Tasks run (`"run": true`, `lib/taskruns.py`, #3919) comes from the same list as the bottom bar's (claude-sessions,
which adds `tasks runs --sessions --json`), and every request on it goes through the `tasks` command: `send` is `tasks
say N` (the next turn, kept while one runs; `submit` doesn't matter), `stop` `tasks stop N`, Allow, Deny and a
question's answers `tasks permit --request ASK N allow|session|deny [--answer …]` (`session`: Allow for this session, where
the ask names its kind: the permission's `session`), its log `tasks thread N` (the whole conversation), and
`focus` opens the task in Tasks (`tasks task N`); a PM's the same with `tasks pm ACTION LIST`. `close` is refused: there
is no window. Its `permission` and `question` come from what the turn waits for (Tasks' `ask`), its `request` that
ask's id, checked afresh before an answer and again by Tasks as it answers (`--request`). Sending and stopping go through the
desktop: to kitty over its remote control, whatever has the keyboard, the screensaver or the lock included
(`lib/kittysend.py`); another terminal's window comes to the front first, and nothing is typed until it has the keyboard
(refused while locked). How each send went is in the service's log, without its words.

## Tasks

A task's Done, at the end of a Tasks run's view's head and on an Inbox message that names its `task` (beside Archive), #3975:
it reads Not done once the task is, which takes it back. Through the `tasks` command (`lib/taskruns.py`), so Tasks
shows it at once and its own undo has it too.

| Request | Body | Does |
| --- | --- | --- |
| `GET /api/tasks/N` | | `{ "number": 3975, "title": "…", "done": false, "waits": [], "row": {…} }`, 404 when there is no task N. `row`: it as in `GET /api/tasks`, also when that leaves it out (done over 2 days ago), for a *#N* tapped in a conversation (#6058); null without one. `waits`: what its Done asks about first (its run's files uncommitted, why it waits, #4303) |
| `GET /api/tasks/done?n=12,3900` | | `{ "done": { "12": false, "3900": true } }`: whether each is done, at most 200, one no task has left out. For the check on a *#N* in a conversation (`web/taskrefdone.js`, #6369) when `GET /api/tasks` leaves the task out; the computer's alone |
| `POST /api/tasks/N/done` | `{ anyway }` | `tasks done N` (nothing when it is done already); with `waits`, it fails unless `anyway` is true (the user said yes) |
| `POST /api/tasks/N/undone` | | `tasks undone N`: back among the open ones |

### The Tasks view

The page's Tasks view, opened from its card on the home (`web/tasks.js`, #3401; `web/home.js`, #4189), drawn as the
desktop window is (#4198): its sidebar (`web/taskside.js`, in the frame the views share, `web/appframe.js`, #4367) and rows (`web/taskrow.js`); add, done, and a task's page
(#4199: `web/taskpage.js`, its note and tasks inside `web/tasknote.js`, its conversation `web/taskthread.js`), where its
title, due and note change. What a view has, its order and a row's words are the window's own `Status.js` (with its `Order.js`, `Search.js`, `Nest.js` and the kit's `PlainLine.js`), `Kinds.js` and
`NewTask.js` (`web/taskstatus.js` is the shim to them), served as they are under `shared/` (below). Nightdrive's iOS app answers these itself, from its own copy of the tasks synced through the Hub
(nightdrive-companion's `TasksCopy.swift`), so they work with the computer off and with no network; the computer
answers them from Tasks' files (`lib/taskview.py`, its changes through the `tasks` command; the demo's in a folder of
its own). The JSON is the same both ways.

| Request | Body | Answer |
| --- | --- | --- |
| `GET /api/tasks[?since=V]` | | `{ version, today, lists, tasks, source, sync }`; `{ version, same: true }` while V is still the version |
| `POST /api/tasks/add` | `{ title, list, due?, kind?, parent? }` | `{ task }`; in a task (`parent`) it goes in that one's list |
| `POST /api/tasks/edit` | `{ uid, title?, due?, note?, note_base?, done?, steps_done?, anyway? }` | `{ task, undo }`; `undo`: ids for `POST /api/tasks/undo`, which puts back all the change did (a repeat, what it waited for, the tasks inside, #6026), the app's own for an edit it answered (#6034; an app from before that gives none); only the keys given change, `note` with `note_base`, the note it was written from (the page always gives it, #4778): what changed since is merged in by lines, and lines both changed write nothing: `409 { error, conflict: true, note, merged }`, the note now and one with both versions, which the page's sheet goes on from; `due` `""`/null takes it away; `steps_done` ticks the steps the page asked about with the Done; `anyway`: Done though its run's files are uncommitted or it waits, which the page asked about (#4303) |
| `POST /api/tasks/step` | `{ uid, step: { id?, text, cmd, at }, on }` | `{ task, undo }`: a step of the user's own ticked (`on` true) or opened again (#6032), `tasks step` on the computer; never runs its command. `step`: it as the page read it, `at` its place from 0: found by its `id`, else (the app's copy leaves ids out) by its words, its place telling two of the same apart; one no longer there is a 400. The computer's alone: the app sends it on, and its page keeps the tick over the app's copy until the Hub has brought it there (`web/stepticks.js`) |
| `POST /api/tasks/attach` | `{ uid, name, data }` | `{ task, name }`: a picture (`data` its bytes in base64, at most 8 MB; `name`'s suffix a picture's, Tasks' `attach.IMAGES`) into the task's attachments, `<list>/<task>.files/` beside its file, which the Hub carries with it; `name` what it was given there (" 2" before the suffix when taken). The page's New task sheet (`web/tasknew.js`) sends each picture once the task is added, a photo scaled to 2560 px as JPEG first (`web/taskpics.js`, #4416); the computer through `tasks attach`, the app into its copy |
| `GET /api/tasks/live` | | `{ sessions, runs, seen, last, last_before, lands, uncommitted, quick }` (`uncommitted`: by uid, a run's files waiting for a commit, #4303; `quick`: the quick tasks, below): the computer's alone (the app never answers it) |
| `POST /api/tasks/quick/ID/done` | | the Quick tasks view's ✓ (#4493): `tasks quick done ID`, what it answered (a step's tick is its task's); the computer's alone |
| `GET /api/tasks/N/thread` | | `{ number, session, thread }`, `tasks thread N` (the lines as a session's log has them; the tasks its session added are lines `{ kind: "added", from: { kind: "added", tasks: [{ id, number, title, undo }] } }`, a card each, #4484); the computer's alone |
| `POST /api/tasks/N/accept`, `land`, `later` | | the page's buttons (#4199): `tasks accept N`, `tasks land --ready N` (Land's own: Ready after), `tasks snooze N`; what it answered; the next `GET /api/tasks/live` then reads anew, not the answer kept for 2 s (#6199). The computer's alone |
| `POST /api/tasks/N/say` | `{ text }` | `{ queued, reopened }`, `tasks say N`: the next turn (kept while one runs), a session started with none; the computer's alone |
| `GET /api/pm/LIST/thread` | | `{ list, id, name, session, thread }`, `tasks pm show LIST` (LIST the project's id): its project manager's conversation, for the robot in a project's head (`web/taskpm.js`, #4982); `session` `""` before it has one; the computer's alone |
| `POST /api/pm/LIST/say` | `{ text }` | `{ queued, session }`, `tasks pm say LIST`, as the desktop's pane: kept while a turn runs, else a turn; the first starts it in the project's folder. Its pictures go first with `to` `"pm:LIST"` (Tasks' pasted folder for the project); the computer's alone |
| `POST /api/tasks/N/do` | | `{ number }`, an added card's Do task (#4484): `tasks start N`, refused (400) for a task done or with a session already; the computer's alone |
| `POST /api/tasks/undo` | `{ sids }` | `{ undone }`, an added card's Undo, and an edit's (Today's rows): `tasks restore SID` for each (their `undo`, newest first), stopping at the first refused. The app answers its own edits' ids (`app-…`, kept until it is closed, #6034) and sends the computer's on to it |

- `lists`: `[{ id, name, icon, color, pinned, place, archived }]` by name (a list's folder and its `displayname`, `icon`,
  `color`, `pinned`, `place` and `archived` files: Tasks' look.py, pin.py, archive.py; `""`, 0 and false when it has
  none). `pinned` is its place among the pinned, `place` among the rest (0: by name, after those placed).
- `tasks`: the open ones and those done in the last 2 days, each `{ uid, list, title, note, due, done, completed,
  kind, number, parent, priority, order, rank, created, inner, session, waiting, waiting_at, waiting_by, ready_at, plan_at,
  accepted, steps, waits_for }`: `due` and `completed` local, `YYYY-MM-DD` or
  `YYYY-MM-DDTHH:MM` (null for none); `kind` bug, feature, idea or ""; `number` null until a computer numbers it (a
  task added in the app, #4072); `parent` the UID of the task it is in; `priority` high, low or ""; `order` its place
  (X-APPLE-SORT-ORDER, else the seconds from 2001 to its creation); `rank` 0 high, 1 normal, 2 low, or the tier a
  move on the desktop put it in (X-NIGHTDRIVE-PLACED, Tasks' order.rank, #4871), which comes before `order` among
  those due together (an app's copy without it: by `priority`); `inner` `{ open, done }`, the count of the tasks
  inside it, done ones of any age too. What Needs you reads in the task's file (#4198): `session` its Claude
  session's id (`X-NIGHTDRIVE-SESSION`), `waiting` why it waits for you and `waiting_at` since when, `waiting_by` the
  number of the task whose session asks it (0), `ready_at` when Claude said it is done, `plan_at` when its plan was
  ready (kept through later turns, #6233), `accepted` its plan accepted (stamps as `20261202T093000Z`, `""` for none; a done task's are `""`), `steps`
  the steps of the user's own (`[{ text, cmd, done, id?, icon? }]`, #4205; `icon` its sort's Lucide name, #4518; an older
  step has no `id` or `icon`), which its Done asks about first, `waits_for` the numbers of the tasks it waits
  for before Ready (#4369, `X-NIGHTDRIVE-WAITS-FOR`; the page keeps those open in its view: "Waiting for #N", out of
  Needs you).
- `GET /api/tasks/live`, for Needs you and the rows' states while the computer answers (`lib/tasklive.py`), for the
  tasks the view has: `sessions` claude-sessions' rows of their sessions (`{ id, status, waitingFor, since, last }`),
  `runs` Tasks' runs by session id (`{ running, queued, status, message, at, started, ask: { tool, at } | null,
  background }`, as `tasks runs --json` without what it asks), `seen` the replies read (`{ uid: { last, at } }`),
  `last` Claude's last line by uid, `lands` the branches waiting to land by number (`{ to_land, land_word, land_at,
  to_try }`), `quick` Tasks' quick tasks (#4493: a notification put off with Later, a step of the user's own; Tasks'
  `quick.json`) as `[{ id, kind, title, body, app, task: { number, title } | null, until, icon }]`: `kind` later or step,
  `icon` its Lucide name ("" for an older one: its kind's),
  `body` the notification's first line, `app` its app's name, `until` a held step's (shown once it passes), no argv or
  command. The page has the Quick tasks view only while it comes: they aren't in the Hub. The page goes on without it
  when it fails.
- `GET /shared/NAME`: the desktop's files the view shares (`lib/sharedjs.py`): `Status.js`, `Order.js`, `Search.js`, `Nest.js`, `Kinds.js`, `NewTask.js`
  from `plugins/tasks/app`, and the kit's `PlainLine.js`, `WebAddress.js` (where a bare address in text ends) and `CodeBlock.js` (a code block without its list's indent), as ES modules (the `.pragma library` line left out, an `export` of their top-level names
  added) and `glyphs.js`, Icons.qml's code points for the icon font, which is `fonts/lucide` (the windows' light
  stroke). They are in the manifest (The app's copy) as served.
- A task's thread is the computer's alone: the page keeps the last one read of the last 12 tasks on the device
  (localStorage), and in the app with the computer off (the app's 503 for the thread, or no connection) shows that,
  read only, with no field to write in.
- `done: true` closes the tasks inside it too (the page asks first); `false` takes the task alone back.
- `source`: `computer` or `app`; `sync` is the app's, null on the computer: `{ reach: reachable|offline|noHub|unknown,
  pending, last, problem, syncing }`, `pending` the changes waiting for the Hub and `last` the last sync (epoch ms).
  `syncing` is true while a sync is at this collection, whose files then come one by one: the page keeps what it
  shows until it is through, at most 20 s at a time, rather than drawing a copy half written (`web/synchold.js`,
  #5239); an answer asked for whole (no `since`) is drawn all the same. Notes' and Inbox's `sync` say it of theirs.
- A 400 `{ error }` for what can't be done (no title, no such task or list).

## Notes

The page's Notes view, opened from its card on the home (`web/notes.js`, #4074) over the whole screen as the Inbox is,
drawn as the desktop window: the folders and tags, the notes newest first with the search, and a note
(`web/notepage.js`, its Markdown `web/notemd.js`, the requests `web/notedata.js`). Nightdrive's iOS app answers these
itself, from its own copy of `~/Notes` synced through the Hub (nightdrive-companion's `NotesCopy.swift`, the Hub's
`notes` collection and its rule, the Hub's protocol.md › Apps' rules), so they work with the computer off and with no
network; the computer answers them through the `notes` command (`lib/noteview.py`; the demo's in a folder of its own),
so the window's rules hold: the file named after the title, the check against a save made meanwhile, the trash, the
signals. The JSON is the same both ways.

| Request | Body | Answer |
| --- | --- | --- |
| `GET /api/notes[?since=V]` | | `{ version, notes, folders, tags, source, sync }`; `{ version, same: true }` while V is still the version |
| `GET /api/notes/search?q=WORDS` | | `{ query, notes }`: those with every word in the title or text, each with `lines`, the first 3 that have one |
| `GET /api/notes/note?id=ID` | | `{ note }`: its row with `text` (the file as it is, `\r\n` and all) and `md5` (of the text's UTF-8); 404 |
| `GET /api/notes/file?id=PATH` | | a picture in the notes (Notes' kinds: `.png`, `.jpg`, …), for a note's `![](…)`; 404 |
| `POST /api/notes/save` | `{ id, text, expect }` | `{ note }` with its new `md5`; only while the file is still the text of `expect`, else `409 { error, conflict: true, note }`, the note as it is now (with `text` and `md5`); 400 without `expect` |
| `POST /api/notes/save` | `{ folder, text }` | `{ note }`: a new note in `folder` (`""` the top), named after its heading as Notes names one (`Title.md`, `Title 2.md`; `Untitled.md` without one); 400 when it has no words |
| `POST /api/notes/refile` | `{ id, was }` | `{ note, renamed, old_id }`: its file named after its title, if it was named after `was`, the title it had when the page opened it (Notes' refile, on leaving a note written in) |
| `POST /api/notes/trash` | `{ id }` | `{ id, trashed: true }`: to the computer's trash; in the app, deleted from its copy, which a computer's sync puts in its trash |

- `notes`: every note, newest first by when its file was last written (on a device the Hub wrote it, its sync's order
  where nothing else says), each `{ id, title, folder, modified, excerpt, tags }`: `id` its path in the notes
  (`Work/Plan.md`), `title` its first heading or else its file name, `folder` `""` at the top, `modified` local ISO
  with its offset, `excerpt` its first line that isn't a heading, as it reads, `tags` its #tags in order (Notes'
  tags.py: a nested `#work/plans` counts for `#work` too).
- `folders`: `[{ path, name, depth, own, count }]` by path (`count` its notes and those under it); `tags`:
  `[{ name, count }]` by name. A folder with no notes in it is listed where it is a real folder (the computer's), not
  in the app's copy: the Hub carries files.
- `source` and `sync` as the Tasks view's.
- Nothing hidden (a part starting with a dot), no `..`; ids and paths that aren't a note's (or a picture's) are 404.
- A body up to 4 MiB (a note's whole text, at most 1,000,000 characters).
- The page saves a moment after typing stops and when the note is left, then refiles it. A 409 shows *Keep theirs*
  (its text in place) and *Keep mine* (saved again with the note's new `md5` as `expect`); the note left unpicked,
  the page saves its text as a new note, "Title (not saved)", as the window does.
- What isn't saved yet is kept on the device (localStorage, `web/drafts.js`, `web/notedraft.js`, #4778): the page saves
  as it goes out of sight, tries again every 5 s and as the network is back, and a page that was reloaded or ended
  before its save leaves the text for the next one, which saves it the same way (a conflict: "Title (not saved)"). A
  task's note sheet keeps its text so too, and opens with it.

## Inbox

Nightdrive Inbox's messages (docs/inbox.md), over the whole screen from the home's card (`web/inbox.js`; the requests
`web/inboxdata.js`, the buttons `web/inboxbuttons.js`). Nightdrive's iOS app answers the reads and the marks itself,
from its own copy of the inbox synced through the Hub (the Hub's `inbox` collection and its rule, the Hub's
protocol.md › Apps' rules, `tests/cases/inbox_merge.json`), so a message opens with the computer off, pictures and all;
the computer answers them through its own command (`nightdrive inbox … --json`, `lib/inbox.py`), so the store and its
rules are the Inbox's, the same for its window, Claude's tools and this page (#4075). The JSON is the same both ways:
message.json's own fields (config/inbox/store.py). A button is the computer's alone (`press`, below).

The computer's state has `"inbox": { "unread": 3, "total": 16, "stamp": "afba79a1" }`; `stamp` changes with any
message, and the page looks at the list again then. It also looks every 5 s while the view is open (the app's copy
changes with its sync), with `?since=`.

| Request | Body | Answer |
| --- | --- | --- |
| `GET /api/inbox[?since=V&archived=1&q=WORDS]` | | `{ version, messages, total, unread, archived, query, source, sync }`; `{ version, same: true }` while V is still the version |
| `GET /api/inbox/ID` | | the message whole: message.json's fields, `attachments: [{ name, type, size, url }]`, `actions` (each whole); 404 |
| `GET /api/inbox/ID/files/NAME` | | one of its files, only one it lists; byte ranges; 404 |
| `POST /api/inbox/ID/read` | | `{ ok }`: read (the page does when it opens one); `read` keeps its first time |
| `POST /api/inbox/ID/unread` | | `{ ok }`: `read` null |
| `POST /api/inbox/ID/archive` | | `{ ok }`: `archived_at` set (its first time kept) |
| `POST /api/inbox/ID/unarchive` | | `{ ok }`: `archived_at` null, back in the Inbox (the toast's Undo) |
| `POST /api/inbox/ID/press` | `{ which, yes, target, seen }` | the computer's alone: what the button did, `inbox press --json`'s answer; 400 `{ error }` with why not |

- `messages`: the newest 100 not archived (`archived_at` null), the most recently updated first (`updated`, else
  `at`; then the id), each with message.json's fields but `body` (`id`, `title`, `at`, `updated`, `read`,
  `archived_at`, `task`, `made`, `host`, `from`), `attachments` and `actions` as counts. `unread` counts every
  message not archived and not read; `total` those not archived.
- `archived=1` gives the archive's instead (`archived_at` set), `q` those with every word in the title, text, sender
  or task number, case aside (the window's sidebar and search: `inbox list --archived --search`, #4256). The answer
  says which it is (`archived` true, `query` the words, spaces folded) and `unread` stays the inbox's, for the
  sidebar's counts; `version` differs per list, so a `since` from another never answers `same`. An answerer without
  them (an iOS app from before #4256) says neither: the page then shows no archive, and searches the titles and
  senders of the rows it has. Unread is the inbox's list narrowed by the page.
- `from` is its sender as config/inbox/sender.py has it (`kind` claude, app or other); the page makes the lines the
  window shows from it (`web/inboxdata.js`, as query.py does), and adds ` · laptop` when `host` isn't the page's
  computer (the state's `host`).
- `source` and `sync` as the Tasks view's (`"computer"` and `null` from the computer).
- A mark changes that field alone, never `updated`: the Hub's merge takes the sender's fields by `updated`.
- `ID` is a whole id (`20261120-133100-da82`). Ranges (`Range: bytes=…` → 206 with `Content-Range`, 416 past the
  end): iOS's `<audio>` and `<video>` play nothing without them. `?as=m4a` on an audio file gives it as AAC
  (`audio/mp4`), converted by ffmpeg on the computer once and kept in `~/.cache/nightdrive/companion/media` (30 days
  unused): the page asks for that when the browser can't play the file itself, as Safari can't Ogg/Opus
  (`lib/media.py`, `web/media.js`). Video isn't converted. The app gives its copy's file as it is, and passes `?as=m4a`
  on to the computer while it is on.
- `press`: `which` is a button's place among `actions` (`"0"` the first) or `"session"`, the sender's own session;
  `yes` for a run or land button, once its card has shown it (a run's command and folder, a land's commits: a land
  without `yes` answers `{ ask: true, commits, base, checkout }` for the card); `target` for a try button with several
  things to try (its answer without one: `{ choose: [{ id, label, ready }] }`); `seen`, the button (an object) as
  `show` gave it, passed on as `inbox press --seen`: 400 when another has taken its place since (an update taken back
  and made again while its card was open), and nothing is done. The page sends it with every button among `actions`.
  Open, run, session, try and land act on the computer the message was left on (press.py's LOCAL): elsewhere they answer 400 with where they work, and the page
  dims them, as it does while the computer is off. An address opens in the device's browser and a task in the page's
  Tasks view (`nightdrive:open-task`), so they are never pressed. The app passes `press` on to the computer, 503 while
  it is off. Push isn't here yet.

## Calendar

The home's Today tile (`web/tiletoday.js`, #4286) and the Today view ask (`web/todayevents.js`) the computer's Calendar for today's events (`lib/calendarview.py`,
#4284; the demo's are made up around now). Only the computer answers it. With the computer off, they ask the iOS
app for the computer's copy through the Hub, `GET /app/calendar/<host>` (The calendar copy, below), shown dimmed with
its time; without one, the page's own last answer.

| Request | Answer |
| --- | --- |
| `GET /api/calendar/today` | `{ installed: true, from, to, events }`; `{ installed: false }` without the Calendar plugin on; `500 { error }` when Calendar didn't answer |

- `from` is today, `to` the day after tomorrow (YYYY-MM-DD): the events of today and tomorrow, as
  `calendar events FROM TO --json` gives them, in its order (by day, the all-day ones first, then by start).
- Each event `{ title, start, end, all_day, location, calendar_name, color, meeting }`: `start` and `end` local
  `YYYY-MM-DDTHH:MM`, or the day for an all-day one, whose `end` is its last day; an event of several days comes once,
  with its own start; `color` the calendar's (`#RRGGBB`); `meeting` `{ url, service }`, the link that joins its video
  call, or `null`. Notes, ids and reminders stay on the computer.
- The answer is kept until an event is added, changed or removed (`calendar.event.*` on the signal bus, a sync's too),
  a sync ends, or the day turns; at most 15 minutes (one without the bus), so asking each time the home shows is cheap.

## Today

The Today view (`web/todayview.js`, #6026) shows the desktop's Today: `lib/todayview.py` runs its `today show --json` and
cuts the answer to what the rows show. Only the computer answers it. The events aren't in it: they are Calendar's (above),
which has tomorrow's too.

| Request | Answer |
| --- | --- |
| `GET /api/today[?fresh=1]` | `{ installed: true, date, sources, errors, tasks, needs, quick, mail, inbox, sessions, suggestions }`; `{ installed: false }` without the Today plugin on; `500 { error }` when Today didn't answer |

- `sources`: the parts whose app the computer has; `errors`: `{ part: why }` for one that didn't answer.
- `tasks`: `{ id, number, title, due, overdue, list }`; `needs` the same with `state` (`waiting`, `plan`, `ready`) and `why`.
- `quick`: `{ id, kind, title, source, icon }`; `sessions`: `{ id, name, window, status, task }`; `suggestions`:
  `{ task, title, why }`, the ones kept for the day while they are on, never asked for by this.
- `mail`: `{ total, threads: [{ date, authors, subject }] }`; `inbox`: `{ unread, messages: [{ id, title, at, from }] }`. The
  totals count those left out of the lists. The mail goes only in this answer: nothing of it is written to the Hub, and the
  page keeps it in memory alone.
- The answer is kept 20 s; `fresh=1` has one asked for after the request came.

The page draws a change made on it over the review until a later one agrees (`web/todaydesk.js`), as the app's reaches the
computer through the Hub. With the computer off, or without the plugin, it makes the parts it can from its own copies by
the same rules (`web/todayparts.js`; `lib/todayparts_test.py` holds them to `plugins/today/lib/gather.py`).

## Deck

The home's Now playing tile (`web/tiledeck.js`, #4288) shows what Deck plays on the computer, with its buttons
(`lib/deckview.py`, #4287; the demo plays a made-up album). It comes in the state, as `deck`, which is there only with
the Deck plugin on.

- `deck`: `{ running, playing, title, artist, album, position_ms, duration_ms, liked, at, cover }`, from
  `deck status --json`; `{ running: false, playing: false }` when Deck isn't running (or didn't answer), and empty
  `title`s with nothing loaded. `position_ms` is the position at `at` (ms since the epoch, the computer's clock): while
  `playing`, the page moves it on itself, as Deck writes its state only when more than the position changes. No URIs,
  queue or radio are in the state: the Deck view asks for them (`/api/deck/playing`, below) while it is open.
- It is asked again when Deck says something changed (`deck.track`, `deck.state`, `deck.liked` on the signal bus), a
  second after a control, and at least every minute (5 s without the bus), so a skip on the desktop reaches the page
  at once.

| Request | Answer |
| --- | --- |
| `GET /api/deck` | the state's `deck` now; `404` without the Deck plugin |
| `POST /api/deck/control` `{ action }` | `toggle`, `next`, `previous` or `like` (Deck's like toggles), run as `deck ctl ACTION`: `{ ok, deck }`; anything else `400`, a failing Deck `500` |
| `GET /api/deck/cover?v=COVER` | the album's cover, `COVER` the state's `cover` (an id, `null` without one); `404` for any other id, `502` when it couldn't be fetched |

- The page's CSP takes images from its own origin only, so the server fetches the cover (from Spotify's CDN alone,
  the address Deck's state file or its window's `covers.json` has) and hands it over; the last 16 are kept, and the
  browser keeps each for a day, as its id changes with the cover.

### The Deck view

A tap on the Now playing tile opens Deck over the whole screen (`web/deck.js`, `deckrows.js`, `deckplayer.js`,
`deckdata.js`; #3186), as the desktop's window: Now playing, Shelf (its artists or albums), Curated, Radio, Search, Queue
and History, an artist's and an album's pages, and the player under them. The computer's side is `lib/decklib.py` over
Deck's own files (the shelf, Curated, history, what was listened to, the genre favourites, as the window reads them)
and commands, with plays through `plugins/deck/lib/playback.py` as Claude's tools (it starts Deck's player when none
runs). `404` for all of them without the Deck plugin. The demo has a made-up library whose albums play in its tile.

| Request | Answer |
| --- | --- |
| `GET /api/deck/library` | `{ shelf, curated: { round, albums }, history, heard: { URI: "Listened" \| "2 of 9" }, genres: [{ id, name, fav, own }] }`; an album `{ uri, name, artist, artist_id, year }`, Curated's with `reason`, the history's with `at` (epoch s) |
| `GET /api/deck/playing` | `deck status --json` whole: the state's fields with `track_uri`, `album_uri`, `queued`, `queue` (each `{ uri, title, artist, duration_ms, album_uri }`), `radio` (`{ genre, name }` or null), `error` |
| `GET /api/deck/search?q=WORDS` | `deck search --json`: `{ artists: [{ id, name }], albums, songs: [{ uri, name, artist, duration_ms, album }] }`; under 2 letters `400` |
| `GET /api/deck/album?uri=spotify:album:…` | `deck album-tracks --json`: `{ album, tracks: [{ uri, name, artist, duration_ms }] }` |
| `GET /api/deck/artist?id=ID` | `deck artist-albums --json`: the artist's albums |
| `GET /api/deck/speakers` | `nightdrive sound`: `{ volume, muted, output, outputs: [{ name, description, current }] }` |
| `GET /api/deck/art?uri=spotify:album:…` | an album's cover or (`spotify:artist:…`) an artist's picture; `404` without one, `502` when it couldn't be fetched |
| `POST /api/deck/play` | `{ album }`, `{ track, album }` (the song, then its album on), `{ genre }` (its radio) or `{ pick: any\|shelf\|curated }` (Pick for me): `{ ok, playing }` |
| `POST /api/deck/queue` | `{ album }` or `{ track, album }`: at the end of the queue |
| `POST /api/deck/unqueue` `{ index }`, `/clear` | `deck ctl unqueue N`, `deck ctl queue-clear` |
| `POST /api/deck/jump` `{ index, track }` | a queued track now (a tap in Queue, as Enter on the desktop): `deck ctl unqueue 0` for each track before it, then `deck ctl next`; `404` when the queue no longer has `track` at `index` |
| `POST /api/deck/seek` `{ ms }` | `deck ctl seek MS` |
| `POST /api/deck/speaker` `{ name }` | the computer's sound output (`nightdrive sound output NAME`, one `speakers` lists): the speakers after |
| `POST /api/deck/volume` `{ volume }` | the output's volume, 0–100: the speakers after |

- Every value is checked before it reaches a command line (a URI or id's form, a genre's, a listed output's name; a
  search's leading `-` dropped): anything else `400`, a request that isn't one `404`, a failing Deck `500` with its words.
- Search, an artist and an album are requests to Spotify, which blocks Deck for hours after too many: the server keeps
  the last 64 answers (a search for 10 minutes), the page keeps its own, and it searches only when asked (the field's
  Enter or button), never per key.
- Covers: Deck's `covers.json` (the window fills it), else Spotify's oEmbed for the URI (no sign-in, remembered), the
  image from Spotify's CDN only and the last 200 kept; `covers.json` isn't written here.
- The speaker and the volume are the computer's sound output, the same as the Sound menu's: Deck plays through it.

## Studio

The Studio view (`web/studio.js`, #5328) lists the songs Studio exported for the Hub (`plugins/studio/app/songsync.py`)
from the Hub's folder on this computer (`lib/studioview.py`), every computer's, and plays one in the page's `<audio>`.
The home's Studio card is there with the Studio plugin on (the state's `plugins`). The demo lists made-up songs.

| Request | Answer |
| --- | --- |
| `GET /api/studio` | `{ songs: [{ id, name, host, seconds, changed, url }], hosts, control }`, newest first: `id` is `HOST/NAME`, `changed` when the song last changed (epoch s), `url` its file, `control` whether this computer has Studio to control (below) |
| `GET /api/studio/HOST/NAME.m4a` | the song's AAC, in byte ranges as media.py serves (`206`); `404` for anything but one file in one computer's folder |

- A song is listed by its `NAME.json` and only with its `.m4a` beside it; names are checked (no dots first, no `/`,
  no link out of the folder), as any device of the person's may write there.

### Studio's control surface

The song open in Studio on this computer, turned from an iPad while its keyboard is played (#5292). The Studio view's
Control (`web/studiocontrol.js`, #5727) shows it: `studiolive.js` keeps the stream and sends, `studiosound.js` has the
sounds, `studiofx.js` the effects (#5729), `studiomixer.js` the mixer (#5730), `studioscope.js` the curve, `studioknob.js` a slider, `studioawake.js` the screen kept on (#5731), all in Studio's own words, ranges and presets
(`studiolibs.js`, shared by `lib/sharedjs.py`). `lib/studiolive.py` passes between the page and Studio's window, which listens on
`$XDG_RUNTIME_DIR/nightdrive/studio-remote.sock` (`plugins/studio/app/RemoteControl.qml`) and checks every change
(`remote.js`). With two Studios open the first has it.

| Request | Answer |
| --- | --- |
| `GET /api/studio/live` | an event stream, open only while the view shows |
| `POST /api/studio/live` `{ client, era, ops, held, levels }` | `200 { ok }` once Studio has made the changes. `409 { gone }`: no such stream, open it again. `409 { stale }`: the song was replaced meanwhile. `400`: a change it doesn't take. `503`: Studio isn't open, or didn't answer in 3 s |
| `POST /api/studio/open` | opens Studio's window on the computer, or brings it forward: `200 { ok }` once started (the stream says when it is there), `400` where Studio isn't installed |

The stream's events:

- `state` `{ client, open, era, parts }`: the whole, at the start and when Studio opens or closes (`open` false, `parts`
  empty). `client` names this stream in the page's POSTs.
- `change` `{ era, parts }`: the parts that changed, each whole. At most one in 30 ms; only the newest waits for a slow page.
- `levels` `{ levels: { track id: peak }, peak, input }` (`input`: the armed track's input), each the loudest since the last, at most ten a second and only when they
  change, once a POST has said `levels: true` (until `false`; a new stream, or Studio opened again, needs it said again).
- `say` `{ text }`: something went wrong in Studio (a take the disk refused, nothing recorded), in its words to show.
- `ping` every 15 s without another.

The parts: `song` `{ name, tempo, bars, beatsPerBar, undo, redo }` (null with none open), `tracks`
`[{ id, name, kind, volume, pan, mute, solo }]`, `picked` (a track's id), `sound` of the picked track
(`{ track, kind }` and its `synth`, `fm`, `kit`, or `program` and `sound`), its `effects` and the `master`'s
(`[{ type, on, params }]`), `transport` `{ playing, recording, counting, countLeft, canRecord, noTake, armed, metronome, beat }` (`countLeft`: the count-in's beats left in its bar, 4 3 2 1; `canRecord`: a take begun now would record something, else `noTake` says why not; `armed`: the audio track whose input is open for a take, or null; `beat`: whole beats from the song's start, the playhead's or the marker's, so once a beat while playing) and `instruments`
`{ kits, programs }`. Never the notes.

`ops` is a list of changes, made all or none. Values are the song's own (`synthrows.js`, `fm_presets.js`, `effects.js`,
`mix.js` name and range them); a number past its ends stops there:

| `op` | Its fields |
| --- | --- |
| `synth`, `fm`, `sound` | `track`, `values` `{ control: value }`; a synth row's `null` puts it back at its preset's place |
| `mix` | `track`, `values`: `volume`, `pan`, `mute`, `solo` |
| `effect` | `track` (or `"master"`), `index`, `type`, and any of `values`, `preset`, `on` |
| `preset`, `kit`, `program`, `pick` | `track`, and `name`, `kit` or `program` |
| `arm` | `track` (an audio track), `on`; one at a time, not an undo step |
| `button` | `name`: `play`, `stop`, `restart`, `punch` (Record: from a stop after the count-in, while playing in and out at once), `record` (a take again from the marker after the count-in), `click` (the metronome); `undo` and `redo`, each alone |

- `era` is the one last told in the stream: a change made for a song since replaced (another opened, an undo) is refused.
  Only the transport's buttons need none. Take it from the stream alone, never guess the next.
- `held: true` says fingers are still down after this. All until a POST without it is one undo step. While they rest,
  say it again every second (`ops: []`): the step ends after 3 s of silence, or when the stream closes.
- Send one POST at a time, with only the newest value of each control.
- `/studiolag.html`, opened by its address, measures the way to Studio and back from the device it is open on.

## Recorder

The Recorder view (`web/recorder.js`, #5511) records an idea on the phone or iPad and shows what it said once a computer
has transcribed it. Recording is the iOS app's own (bridge 6's `recorder`, The app below: AAC, so it goes on with the
screen locked); the page lists and reads. The home's Recorder card is there with the Recorder plugin on (the state's
`plugins`), dimmed with the computer off only in a browser. The demo lists made-up recordings.

| Request | Answer |
| --- | --- |
| `GET /api/recorder` | `{ recordings: [{ name, seconds, made, state, snippet, audio, phone }], installed }`, newest first: `made` epoch s, `snippet` the transcript's start without its `[mm:ss]` marks, `audio` its sound's URL or null, `phone` true for the app's own copy |
| `GET /api/recorder/NAME` | the same with `transcript`: its text (`[mm:ss] words` paragraphs), null while there is none; `404` for no such one |
| `GET /api/recorder/NAME/audio` | its sound in byte ranges (`206`): the computer's WAV, the app's m4a |
| `POST /api/recorder/NAME/delete` | the app's only: its own copy goes (a computer keeps what it took in) |
| `POST /api/recorder/upload?device=D&name=N` | the computer's: the body, the app's m4a, taken into Recorder (`incoming.py put`), `{ imported, had, failed }`; `400` for a name that isn't one file name |

- `state`: `waiting` (not yet on the Hub, or the computer with no Hub), `sent` (on the Hub, no computer has taken it
  in), `transcribing` (taken in, no transcript yet), `done`, and on the computer `recorded` (no transcript, not being
  made: Transcribe new recordings automatically off).
- In the app the app answers these itself (its RecorderAPI): its own recordings, each linked by its name to the
  transcript that came back, and the computers' other transcripts. A browser gets the computer's: Recorder's folder.
- The way there (#5511): with a Hub, the app writes `recorder-in/<device>/NAME.m4a` to its copy, which goes when the
  Hub answers (made offline, it waits); a computer with Recorder pulls it, converts it into Recorder's WAV of the same
  name (`plugins/recorder/lib/incoming.py`; with two on, the one that wrote `<device>/NAME.claim` there first,
  `config/hub/lib/recorder_claim.py`), transcribes it with Voxtype when Transcribe new recordings automatically is on, and removes
  the m4a, which tells the app. The transcript comes back in the `recorder` collection, whose `*.txt` the app syncs
  (never the WAVs). With no Hub the app posts it to `/api/recorder/upload` once the computer answers, and fetches
  `/api/recorder/NAME` for its transcript. Names are `YYYY-MM-DD HH.MM <device> <id>` (*2026-12-20 09.14 iPhone 3f2a*: the device's kind and its id's first
  letters), which no computer's recording and no other device's has.

## Podcasts

The Podcasts view (`web/podcasts.js`, #5741): New episodes by day, Up Next, the podcasts, a podcast's and an episode's
page, a search. The iOS app plays the episodes itself (bridge 8's `podcasts`, The app below), with the screen locked and
the computer off, so it answers all of these itself (its PodcastsAPI) from its copy of the Hub's `podcasts` collection,
or with no Hub from its own; a browser gets the computer's, through the plugin's command (`lib/podcastsview.py`), and
plays nothing. The home's card is there with the Podcasts plugin on, dimmed with the computer off only in a browser.

| Request | Answer |
| --- | --- |
| `GET /api/podcasts[?page=ID]` | `{ host, podcasts, new, queue, now, fetching, page }`, as `podcasts view` (plugins/podcasts/lib/window.py): `new` the newest first, `now` what plays or played last, `page` the podcast ID with its episodes (`items`). The app adds `downloads` (`{ episode: bytes }` on the device), `coming` (`{ episode: 0–1 }`, below 0 while the size isn't known), `settings`, `offline` and `sync` |
| `GET /api/podcasts/search?q=WORDS` | `{ found: [{ id, title, author, feed, image, genre, subscribed }] }` from Apple's directory |
| `GET /api/podcasts/look?of=REF` | `{ id }`: a podcast by its feed's address, its Apple address or its id, read so that `?page=` has it, subscribed to or not |
| `GET /api/podcasts/cover?of=URL` | a feed's picture, fetched by the computer or the app (the page's CSP allows only its own) |
| `POST /api/podcasts/act` | `{ do, … }`: `subscribe`, `unsubscribe` (`podcast`: an address, an id); `queue` (`episode`, `at` 1 the first), `unqueue`, `move` (`at`), `played`, `unplayed`, `place` (`to` s); `fetch`. The app's too: `download`, `undownload`, `settings` (`back`, `on`, `downloads`). `feed` beside an episode is its podcast's address when that isn't subscribed to |
| `POST /api/ask/podcasts` | `{ say, country? }`: For you (#5742): Claude picks podcasts for these words, in the background (`lib/podcastsuggest.py`). Under `/api/ask` as the app sends that on to the computer, or with it off to the Hub, and answers `/api/podcasts` itself |
| `GET /api/ask/podcasts` | `{ say, state: "" \| asking \| done \| failed, found, error }`: the latest; `found` as the search's, with `why` and `newest` (an episode with its `feed`) |

- An episode: `{ id: "PODCAST/EPISODE", podcast, title, url, type, secs, published, image, about, link, place, played,
  queued, at, by, feed? }`; `at` (ms) and `by` when and on which device its place was last changed.
- An error is `4xx`/`502` with `{ error }` in words. Addresses are held to the public web on both sides, but for a
  podcast the user added from their own network.
- The rules (one place, Up Next, what a start does) are the plugin's `changes.py` and the app's `PodcastsCopy+Changes`:
  change both together. How two devices' changes merge is the Hub's docs/podcasts.md.

## Maps

The Maps view (`web/maps.js`, #6020): the desktop's map, a search, a place's card and the user's own places. The home's
card is there with the Maps plugin on; it isn't dimmed with the computer off, as only the places are the computer's.

| Request | Answer |
| --- | --- |
| `GET /api/maps` | `{ host, places, routes, settings }`: Home, Work, then Favourites, as the window's sidebar has them (`favourites.py list --json`); `routes`: the saved ones, `null` when they can't be read; `settings` `{ power, plug, car, imperial }`: the charging points' filter, the car's plug, miles (`prefs.py`) |
| `GET /api/maps/traffic?box=W,S,E,N` | the traffic's disturbances for the map, as `plugins/maps/lib/traffic.py`'s `layer` gives them for that box, and their `stamp`; `&seen=STAMP` answers only `{ same: true }` while they are the same |
| `POST /api/maps/save` | a place as the search gives it, with `name` and `note`; or `{ key, name, note, address, was, whole }` changes one: `was` what the page had, so what changed elsewhere stays, `whole` the place, for one removed since |
| `POST /api/maps/remove` | `{ key }` |
| `POST /api/maps/address`, `noaddress` | `{ which: home \| work, lat, lng, address, move }`: Home's or Work's; `{ which }` takes it away |
| `POST /api/maps/back` | `{ undo }`: what the two above answered, undone |
| `POST /api/maps/route` | `{ places: [{ lat, lng } …], mode: car \| bike \| foot, hold, now }`: a route's ways, by `maps route` (`lib/mapsroute.py`): `{ mode, routes, held, car, traffic }`, a way its `line`, times, `parts` and `hold` (what a picked one is kept to by, sent back with the next request), `traffic` what is on each. `now`: a place is the device's, and the route service's answer isn't kept on the disk |
| `POST /api/maps/suggest` | the route, and `{ kind, charges, lang, plug }`, `at` with `before` or `after` (seconds of driving; Earlier, Later), or `want`, one of the others to be weighed alone: `{ kind, place, others, trouble }` (`suggest.py`; `kind` one of `maps/suggest.json`'s) |
| `POST /api/maps/chargeplan` | the route and `{ wish }`: the stops the car's charge needs, `{ stops, seconds, charging, metres, end, guessed, trouble, dropped }` (`chargeplan.py`) |
| `POST /api/maps/chargeswap` | the route and `{ wish, current, stops, seconds }`: the other chargers for one of those, `{ others }`, each with the `wish` that takes it (`chargeswap.py`). For one the route has already it is left out of `places`, and `current` has the `leg` it was on: `{ lat, lng, leg }` |
| `POST /api/maps/saveroute`, `removeroute` | a route in `routestore.py`'s shape, its `key` made by the page, or `{ key, name }` to rename; `{ key }`. → `{ ok, routes, saved \| removed }`. Not queued: they need the computer |

- A change answers `{ ok, places, saved \| removed \| undo }`. `400` (and the recorded demo's `409`) is a refusal, which the page tells and drops; `502` or no
  answer is tried again, five times at most for a `502`. Each has `op`, the change's id: one sent again after its answer
  was lost gets the same answer and isn't done twice (`lib/mapsview.py` remembers the last 200).
- The state's `maps` is a stamp of the places' and the settings' files: when it changes, the page asks for them again.
- **A route** (#6114): `web/mapsway.js` its state and rules (the desktop's `Route.qml`, `RoutePick.qml` and `RouteKeep.qml`), `mapswaycard.js` its card,
  `mapswayview.js` the taps and the map, `mapswayask.js` who finds it. The order of the stops and the charge's sums are the desktop's own code (`shared/Stops.js`,
  `Charge.js`). The computer finds the ways; when it doesn't answer (45 s, 4 s for one that seemed off already) the device asks FOSSGIS's Valhalla itself
  (`mapsvalhalla.js`; `maps_route_same_test.py` holds it to `valhalla.py`), which allows any page: one request a second at most, answers kept for a day,
  the app named in `X-Client-Id`. That has the ways and nothing of the car, the traffic or keeping to a way picked, and the card says so.
- **A suggested stop** (#6115): `web/mapssuggest.js` its state and rules (the desktop's `SuggestStops.qml`, `ChargePlan.qml` and `ChargeStops.qml`), `mapssuggestcard.js` the buttons and its card; the
  words and which part of the way is asked about are the desktop's own code (`shared/Suggest.js`). *The route* in the three requests is `{ places: [{ lat, lng, to }], way, hold, mode, car, now }`:
  `to` what is charged to there, `way` which of the ways, `car` the one `route` told, with the charge and winter it is counted with. All that is needed is in the request, and nothing in it or in the answer is the
  computer's own, so another that has Maps' code can answer the same. The plan is asked for when a button is pressed, not with the route. With `now` nothing looked up is kept on the disk.
- **A charger on the route** (#6142): `web/mapsstop.js` (the desktop's `ChargeStops.qml` and `ChargeSwap.qml`), its card `mapsstopcard.js`. Another in its place is asked of `chargeswap`, and the one picked
  goes on the route once `chargeplan` with its `wish` has a plan. How a charger is now comes from the device's own charging points (`mapscharging.js`).
- An open route is in memory only. One from where the device is (`now`) can't be saved, its answer is kept neither on the device nor on the computer, and its
  places are in the body of the request to the computer, not in its address, so no log there has them. A tap on its mark looks nothing up. Valhalla takes them
  in the address, and its answers come without cache headers, so the browser has nothing to use again.
- **Saved routes** (`web/mapsroutes.js`, #6083) come with the places as `routes` (`plugins/maps/lib/routestore.py`'s shape); one opened is found anew.
  *Open in* (`web/mapsdirections.js`, where the choice of the app is) gives Apple Maps or Google Maps the stops and the destination as points, no names and no start, so they guide from where the phone is;
  neither's links take a way to keep to.
- **The map** is `plugins/maps/app/web`'s own, not a copy: `maps/map.js` and what it loads, `maps/osmwords.json` (what
  OpenStreetMap's tags are called), `maps/kinds.json` (the kinds of service) and `maps/zones.json` (`lib/mapsfiles.py`). They are in the manifest while Maps is on, and
  the page loads them (1.5 MB) as the view opens. A new module of the map's goes in `mapsfiles.FILES`.
- **Whose data shows** is behind the © button (`web/mapscredit.js`, #6132) in the lower right corner of what shows of the map, as in the window (`MapFoot.qml`): open for
  five seconds at first and with a new source. A new source's line goes there.
- **The traffic's disturbances** (`web/mapstraffic.js`, #6064) come through the computer, unlike the rest: each country has a source and a shape of its own, and those stay in one place
  (`plugins/maps/README.md` › Adding a traffic source). The page knows no country, kind or licence by name: they come with the answer. It asks as Maps opens, every 2 minutes in
  sight, and when the map goes where no source has been asked. With the computer off the last ones show for half an hour, then none.
- **The services** are asked by the device itself, computer on or off: OpenFreeMap the tiles, Photon the search, Nominatim a
  place's details, Fintraffic the charging points. A page's fetch would tell them its address, the computer's name in the tailnet, so a sandboxed frame does
  it (`web/mapsnet.js`, `mapsframe.js`, allowed by its hash): they see `Origin: null` and no referrer. Nominatim gets the app's name as
  the `User-Agent` from WebKit (the iOS app, Safari); Chromium sends its own.
- Their policies: the search waits for a pause of 300 ms and drops the one before; Nominatim is asked only for a place opened
  or tapped, one a second at most. Tiles (80 MB) and answers (4 MB; a search for a day, details for a week) are kept in
  IndexedDB (`web/mapscache.js`), an older one used when there is no connection.
- **Services nearby** (`web/mapsnear.js`, `mapsservices.js`, #6021) are read from the map's own tiles, at most 40 a search (the
  window's 100 would be some 20 MB in a big city), when a kind is picked or the area searched again; the 50 nearest ones'
  hours come in one request to Nominatim and are kept for a week. The buttons' order (`web/mapskinds.js`) is by how often each has been
  picked on the device, in `localStorage`, by the window's own rule (`plugins/maps/app/ServiceKinds.js`, shared).
- **Charging points** (`web/mapscharging.js`, `mapsafirnet.js`): the whole country at once, so Fintraffic doesn't learn where the
  user looks, and nothing before they are turned on or one's card opens. Places and prices (1.7 MB on the way) are kept for a
  day, read in a worker as they are 41 MB of JSON; the states come whole (0.6 MB) once an hour, and each minute they
  show only what has changed. Its `/all` files refuse a request with a header of its own, so only the changes carry the
  `Digitraffic-User` it asks for. The filter is the computer's until another is chosen on the device, which keeps it.
- **Where the device is** (`web/mapshere.js`, #6022): only the iOS app tells it (`here`, The app), once for each press of the
  button, which isn't there without it. The dot and its circle are the map's own (`maps.here`), off after 10 minutes or as the
  view closes; the distances are from it while the map shows it. It goes to no request but a route's started from it (`now`, above), and isn't kept, nor is the view that shows it, and a tap on the dot looks nothing up.
  The services learn what they do anywhere else on the map: the tiles, the search's middle (to a kilometre), the ids of the 50 services
  nearest whose hours are asked, and a point the user taps beside the dot.
- **With the computer off** the page has the last list and a queue of changes in `localStorage` (`web/mapsdata.js`), sent in
  order when it answers. The key of a place is worked out here as `favstore.key_of` does. The Hub isn't asked: the app
  syncs only the collections it knows, so a change made away reaches the other computers once this one is on.
- `web/mapsplace.js`, `mapshours.js`, `mapsservices.js`, `mapsafir.js`, `mapstariff.js` and `mapschargers.js` make of the services'
  answers what `plugins/maps/lib` does; `maps_same_test.py` and `maps_near_same_test.py` hold the two together: change both.
- Claude, the snapshot and the logs never get the places. The demo has made-up ones (`lib/mapsview_demo.py`).

## Forge

The home's Forge card and the print's page (`web/forge.js`, #5499), the phone's version of Forge's PrintingView, come
from `nightforge` on this computer (`lib/forgeview.py`), as the desktop's window and top bar do: the page never reaches
OctoPrint. The state's `forge` is `nightforge status --json` cut to what the page shows, looked at in a thread of its own
every 3 s while it prints, else every 30 s (never while the keyring is still locked, nor without the Forge plugin and a
printer; an answer older than 30 s while it printed, else 90 s, isn't shown). It is there only while there is a print: printing, paused, done and still on the bed (the printer idle with its
last job at 100 %), or waiting for its time; otherwise the state has none and the home no card.

    "forge": { "state": "printing"|"paused"|"done"|"waiting", "name", "progress", "left", "layer", "layers",
               "nozzle": { actual, target }, "bed": { actual, target }, "material", "copies", "models",
               "picture": bool, "waiting": { name, copies, start, ready, by } | null }

| Request | Answer |
| --- | --- |
| `GET /api/forge/camera` | the camera's still (`nightforge camera`), one taken in the last 1.5 s given again; `404` without a camera |
| `GET /api/forge/picture` | the print's own picture, the one the last status named; `404` without |
| `POST /api/forge/pause`, `resume`, `stop`, `cancel` `{ name? }` | `{ ok, name }`: `nightforge`'s own command; `400` with its words when it refused; `409` when `name` (Stop's and Cancel's: the print the page asked about) isn't the one there now |

- The page asks for a still every 2 s while it is open and calls it live while they keep coming, as the desktop's
  window does; without a camera, the print's picture. Stop and Cancel ask first, on the page.
- The demo has a made-up print only with `COMPANION_DEMO_FORGE=1` (its Pause and Stop change only it), so the home's
  other cards keep their places in its pictures.

## Reader

The Reader view (`web/reader.js`, #5420) has the computer's [Reader](../../plugins/reader/README.md) feeds and stories
(`lib/readerview.py`), read through Reader's own commands (`plugins/reader/lib/reader.py view`, `article ID`), so its
lists, their order (lib/rank.py's score) and the marks are the window's; the window's FeedOrder.js and ReadMarks.js are
shared with the page (`shared/`, lib/sharedjs.py). The home's Reader card is there with the Reader plugin on (the
state's `plugins`). The demo lists made-up stories without pictures.

| Request | Answer |
| --- | --- |
| `GET /api/reader` | `{ now, feeds: [{ id, title, site, error, unread, count, newest, fetched }], items: [{ id, feed, title, link, author, published, summary, image: { url, w, h } \| null, words, read, saved, later, score }], version, fetching }`, newest first; `?since=VERSION` answers `{ same: true, version, now, fetching }` while nothing changed |
| `GET /api/reader/article/ID` | `{ id, blocks, partial, error, image }`: the text as `{ t: p\|h\|q\|li\|pre, h }` (HTML with only `<b> <i> <br>` and `http(s)` links) and `{ t: img, src, w, h, cap }`; `502` when Reader failed |
| `GET /api/reader/img/NAME` | a picture of Reader's cache (`~/.cache/reader/images`, a 20-hex name), `404` for anything else |
| `POST /api/reader/MARK` `{ id }` | `MARK` is `opened`, `seen`, `unseen`, `save`, `unsave`, `later` or `unlater`, through `reader` (an open window reloads); `{ ok: true }` |
| `POST /api/reader/fetch` | `reader fetch` started in the background (`{ fetching: true }`); the view's `fetching` says while it runs |

- Pictures come only from Reader's cache, never from the stories' sites: the page's CSP allows only its own, and the
  sites learn nothing of the device. A story's text is rebuilt from Reader's StyledText here, every other tag escaped.
- Reader fetches only while its window is open; the page asks for a fetch on opening the view when the newest is older
  than the window's half hour.

## Ask Claude

The desktop's Ask Claude (`hypr/scripts/ask-claude`, docs/claude.md), behind the home's round button (`web/askfab.js`) in a view
(`web/ask.js`, `lib/ask.py`, #4397): the same conversation as its toast, the latest one (`ask/current`), so a request
here goes on with what was asked at the desk and the other way round. Claude runs with Nightdrive's tools only, Access
and its cards deciding as on the desktop.

The state's `ask`: `id` (the conversation), `size` (bytes of its `events.jsonl` read so far, whole lines), `at` (ms,
its last change), `running`, `prompt` (the last request's start, 80 characters), `status` and `ended` (how and when the
last turn ended: `done`, `error`, `timeout`, `cancelled`), `turn` (ms, when its last request was made); `{}` before the first. As `size` grows, the page asks for the
new events:

| Request | Answers |
| --- | --- |
| `GET /api/ask?id=ID&from=N` | `{ id, lines, next, more }`: the events from byte N, slimmed; ask again from `next` while `more` |
| `GET /api/ask/results?id=ID` | `{ cards }`: what Claude found (`results.json`, `config/mcp/results.py`) |
| `GET /api/ask/files/NAME?id=ID` | a card's file (a sound, a picture: ranges, `?as=m4a` as Inbox's), only one a card names |
| `POST /api/ask` | `{ text, dictated?, fresh?, attach? }` → `{ id }`: a request (`ask-claude --start`); `attach`, at most 10 paths of pictures `POST /api/pictures` kept for `"ask"` (no other file), goes as `--attach` and Companion's copies are removed once the conversation has its own |
| `POST /api/ask/cancel` | stops the running turn |

The lines are the desktop's own events (Claude Code's stream-json and Nightdrive's `nightdrive_turn`/`nightdrive_end`),
which the page reads with the toast's code, `AskClaudeEvents.js` (served under `shared/`, `lib/sharedjs.py`). They are
slimmed on the way: a tool's result says only whether it failed, never what it read (a mail, a note), a step's
arguments keep only short strings, and the answer's pieces as it was written come joined. A request goes on with the
conversation, or starts one (`--name`, its first line) with `fresh` (the view's New) or after 15 minutes without a turn,
as the toast's does. `dictated`: held and talked, so Claude gets the dictation's prompt and marks an answer it isn't sure
of (`[?]`, `AskClaudeUnsure.js`): the view shows that answer, or an error, large with the field open (#3122). `409`
while a turn runs (one at a time, the desktop's too), `503` without Claude Code or the tools.

**On the Hub** (#4422): with the computer off, Nightdrive's iOS app sends `/api/ask…` to the Hub's Ask Claude instead
(`config/hub/ask/server.py`, #4421: the Hub's host, port 8471), which answers these same requests (no cards' files)
and `GET /api/ask/state` → `{ ask, limit: { used, max }, hub: true }`, `ask` as the state's. With no state stream from
it, the page asks for that every 20 s, every 1.5 s while a request runs (`web/askdata.js`); its `hub: true` lights the
tile ("On the Hub") and the view says *On the Hub: Tasks, Notes, Inbox and Podcasts only*. Without one, the app answers `503`
(or the Hub's machine `404`) and the tile stays dimmed. `429` past its requests a day.

The view shows the newer of the two conversations by its last request (`turn`; `at` and `ended` without one, which a
turn cut off and given its end on waking moves; `web/askpick.js`, #5105), not
the one requests reach: a computer woken for a moment no longer puts its old conversation in place of the Hub's. The
page keeps each machine's latest (`{ id, at, ended, status }`) and the shown one's entries in localStorage
(`nightdrive.ask`), so it still shows with its machine out of reach; a request then goes with `fresh`, since that
conversation can't go on on the other machine. The Hub's answer to a request says `"hub": true`, so the page knows
which machine took it as the app changes its route. A turn the other machine was in when it went is shown stopped (it is
read whole again once its machine is back), without its cards' files or an unsure answer's *answer it below*.

## Cards

Nightdrive's confirmation cards (`config/mcp/confirm.py`, docs/claude.md › The card) on the phone while you are away
(`lib/cards.py`, `web/card.js`, #4398). `confirm.py` offers each card on `$XDG_RUNTIME_DIR/nightdrive/companion-card.sock`
(this user's processes only; client `config/mcp/phone.py`), one JSON line asked and one answered:

| Asked | Answered |
| --- | --- |
| `{"op": "offer", "card": {…}}` | `{"id", "desk"}` when taken (`desk`: the screen shows it too, false while locked), else `{"skip": true}` |
| `{"op": "answer", "id"}` | `{"answer": "pending" \| "allow" \| "rest" \| "deny" \| "timeout" \| "gone"}`, an answer once |
| `{"op": "withdraw", "id"}` | `{}`: answered on the screen, or no longer waited for |

Nothing there allows. It is taken while `presence` is away and a phone can see it (a page has the stream open, or a
device is subscribed to push), with `timeout` 300 s, which the screen's card then has too; the first answer counts and
the other card closes. A card over 1 MB of JSON stays the screen's.

The state's `cards`: `[{ "id", "title", "source", "until" }]` (ms), those waiting, without their text. The page asks for
the one it shows and answers it:

| Request | Answers |
| --- | --- |
| `GET /api/cards/ID` | the card as the screen gets it: `title`, `source`, `heading`, `note`, `fields` (`label`, `text`, `mono`), `rest`, `until` |
| `POST /api/cards/ID/allow` (`deny`, `rest`) | `200`, or `409` when it no longer asks (answered, withdrawn, out of time); `rest` only where the card has it |

Its push (Push, below) is `{"title": "Claude asks", "body": "<tool's title>: Allow or Deny", "app": "claude",
"open": "card"}`: the tool, never what it would send. The card shows over the page by itself as the state has it.

## Actions

Six slots. `GET /api/presets` → `[{ "id": "lock", "label": "Lock", "icon": "lock" }, …]`.

| Request | Body | Does |
| --- | --- | --- |
| `POST /api/actions/N/run` | | Runs slot N (0–5) |
| `POST /api/actions/N` | `{ "preset": "lock" }`, or `{ "label", "icon", "command" }`, or `null` | Sets slot N, `null` empties it |

They're kept in `~/.config/nightdrive/companion.json`. A command runs with `bash -c`, detached, as you.

Answers: `200 {"ok": true}`, or `4xx {"error": "…"}` with the reason in plain words.

## Desktop

The app's Desktop view shows the computer's own screen over VNC (`lib/vncshare.py`, #3185, #4362; the app's side
#4363). Only the app asks: the page has no VNC client.

| Request | Body | Answer |
| --- | --- | --- |
| `POST /api/vnc/start` | `{ "output": "DP-2" }` or `{}` | `{ host, port, username, password, output, outputs: [{ name, label, width, height }], mode: "mirror" }` |
| `POST /api/vnc/start` | `{ "mode": "extend", "width": 2360, "height": 1640, "scale": 2 }` | the same, `output` being `HEADLESS-COMPANION`, `mode: "extend"` |
| `POST /api/vnc/stop` | | `{ "ok": true }` |

- A start runs wayvnc on that output (without one, the screen that has the focus: the first in `outputs`, which lists
  the desk's screens, not VNC Display's) with a password made for this start alone, and answers once it takes
  connections. Another start, with another output or the same, ends the one before and its connection: a new password.
- Extend (#4364, #4395) makes a screen of its own first: a headless output of `width` x `height` pixels at `scale`
  (1, 2 or 3, UIScreen's; another is rounded to the nearest, and each side cut to a multiple of it; sides 200–8192),
  through VNC Display's `lib/headless.py` (a line in `virtual-displays`, which `hypr/virtual-display.lua` reads). It is
  beside the desk's screens, or far off when narrower than 600 points (a phone), on workspace 9 or the next free one
  down, and isn't listed in `outputs`. Every stop below removes it, its windows going to workspace 1; so does a
  server that starts and finds one left. Removed by other means (Displays), the sharing stops. The size is the one at
  the start: a turned device doesn't change it. An older Nightdrive mirrors and answers no `mode`; 400 for a bad size
  or an unknown `mode`.
- `host` is the computer's Tailscale IPv4 address, `port` from 5970 up. Nothing listens on another address: wayvnc is
  on a Unix socket, and the server relays a connection to it only from Tailscale's addresses (100.64.0.0/10,
  fd7a:115c:a1e0::/48), at most two at once.
- Auth: Apple's Diffie-Hellman (security type 30) with `username` and `password`, as RoyalVNCKit has no RSA-AES or
  VeNCrypt; the picture itself isn't encrypted by VNC, but by Tailscale's WireGuard. The pointer is drawn into the
  picture (`-r`); the keyboard is the computer's layout (Settings › Keyboard), so keysyms such as ä land.
- It stops by itself when no client has connected within 60 s of the start, 10 s after the last one left, or when
  wayvnc ends. While it runs, the top bar shows `screen-share` (`topbar/scripts/status screenshare`): dimmed until a
  client is in, orange while it is; its menu's Stop ends the sharing.
- 503 with why when it can't: no wayvnc on the computer, no Tailscale address, wayvnc didn't start; 400 for an output
  that isn't there. The demo answers 503.

## The app

Nightdrive's iOS app (iPhone and iPad; its own repo,
[nightdrive-companion](https://github.com/nightdrive-sh/nightdrive-companion)) shows this page in a web view and adds,
before the page's scripts run, `window.nightdrive`: `{ app: "ios", version: 9, device: "iPad", SpeechRecognition,
microphone, settings, desktop, awake, recorder, podcasts, here }`. A browser has no `window.nightdrive`; version 1 (no `device`, `microphone`, `remote`) is the
app's first, version 2 has no `settings`, version 3 (build 112) doesn't bring new files on a reload, version 4 has no
`desktop`, version 5 no `recorder`, version 6 no
`awake`, version 7 no `podcasts`, version 8 no `here`.

`recorder` (bridge 6, #5511) is the app's own recorder: `start()`, `pause()`, `resume()`, `save()` and `look()` post
`{ op }` to `webkit.messageHandlers.nightdriveRecorder`, and the app answers each, and four times a second while it
records, by firing `nightdrive-recorder` on `window` with `{ state: "idle" | "recording" | "paused", seconds, level
(0–1), name, error }`. Save keeps the recording in the app and sends it on (Recorder, above); a call iOS interrupts
(a phone call) pauses it.

`podcasts` (bridge 8, #5741) is the app's own podcast player: `play(id)`, `resume()`, `pause()`, `toggle()`, `seek(s)`,
`skip(s)` (below 0 back) and `look()` post `{ op, … }` to `webkit.messageHandlers.nightdrivePodcasts`, and the app fires
`nightdrive-podcasts` on `window` with `{ id, playing, loading, at, length }` (s) at each change and twice a second while
it plays, `changed: true` when the lists did (a sync, a download: ask `/api/podcasts` again), `error` once, in words. It
goes on with the screen locked, with iOS's controls there. Started on another device, it stops (*It plays on laptop*).

`here` (bridge 9, #6022) tells where the device is, for the Maps view's button: `ask()` posts `{ id, op: "ask" }` to
`webkit.messageHandlers.nightdriveHere` and is a promise of `{ lat, lon, accuracy (m), precise }` (`precise` false: iOS gives
only an approximate one, Precise Location being off) or `{ error }`: `denied`, `off` (Location Services, for the whole device) or
`failed`. The app answers by `window.nightdrive._here({ id, … })`, only to this page's own origin in the main frame. iOS asks
the user at the first one, for While Using. `settings()` opens the app's page in iOS's Settings. `navigator.geolocation` is
always refused in the app. Whoever calls it keeps the answer in the page: it isn't sent to the computer, the Hub or Claude, nor kept.

`settings()` posts `{ id: 0, op: "settings" }`: the app opens its own screen of computers and the Hub over the page.
The page calls it when the computer's name in its top bar is tapped.

`desktop()` posts `{ id: 0, op: "desktop" }`: the app opens its own view of the computer's screen over the page (#4363,
RoyalVNC), which asks for it with `/api/vnc/start` and ends it with `/api/vnc/stop` when it closes or the app leaves
the front (#3185's contract). The home's Desktop card calls it; the card is there only when `desktop` is, and dims with
the computer off, as Sessions' does.

`awake(on)` (bridge 7, #5731) posts `{ id: 0, op: "awake", on }`: the app keeps the screen on until `false`, a page's load
or the page's end. Studio's Control says it while it has a song (`web/studioawake.js`), and lets go a minute after Studio
closed or the computer went; without it (a browser, an older app) it asks for the browser's Wake Lock.

A tap on the status bar fires `nightdrive-top` on `window` with `{ x }` (#5971): the tap's place across the page in px
(on an iPad, to about 1/24 of its width), `null` on an iPhone, where iOS doesn't tell it. The page scrolls what is in
view to its start (`web/totop.js`). Nothing is called for it, so the bridge's version is the same; an app before it, and a
browser, fire nothing.

`SpeechRecognition` is the app's own dictation (Apple's speech recognition, natively) in the Web Speech API's shape:
`lang`, `continuous`, `interimResults`, `start()`, `stop()`, `abort()`, and `onstart`, `onresult` (`results[0][0].transcript`:
all the words so far; `results[0].isFinal`), `onerror` (`error`: `not-allowed`, `no-speech`, `network`,
`language-not-supported`, `audio-capture`, `aborted`) and `onend`, last and once. `web/speech.js` takes it before the
browser's. Underneath, the page posts `{ id, op: "start" | "stop" | "abort", lang }` to
`webkit.messageHandlers.nightdriveSpeech`, and the app answers by calling `window.nightdrive._speech({ id, type, text,
final, error })`. Only this page's own origin, in the main frame, is heard. A new `start` ends the one before.

A recognition with `remote = true` (its `start` posts `remote: true`) is the computer's dictation, not a button held on
the page: while it listens the app shows a banner of its own over the page, *Listening for <computer>*.
`microphone(wanted)` posts `{ id: 0, op: "microphone", wanted }`: the page says whether the computer wants this device
as its microphone (the state's `mic.wanted`); while it does and the device is charging, the app keeps the screen on.

A tapped push notification (Push, below) shows the computer it came from and fires `nightdrive:open-session` with
`{ id }` (a session's id, as the state's `sessions` have it; web/sessions.js opens its view; `ask`, an Ask Claude
answer's, opens Ask Claude's, web/ask.js; `card`, a confirmation card's, shows by itself, web/card.js) when it has
`open`, else
`nightdrive:open-task` with `{ number }` (web/tasks.js), and `from`, the view its ← goes back to (the Today view). Both are cancelable: the listener calls `preventDefault()`.

## Push

The app's notifications from this computer, most only while nobody is at it (#2894, #4361; config/companion/lib/push.py). The app
registers with its relay (`https://notify.nightdrive.sh/`, Ferry's relay code with Companion's topic), which binds each
address to this computer's VAPID key, and subscribes here:

- `GET /api/push` → `{"vapid": "<P-256 public key, uncompressed point, base64url>"}`, made once on the first ask and
  kept private (`~/.local/state/nightdrive/companion-vapid.pem`, 0600). 404 without push (no python3-cryptography, the
  demo). A new key: the app registers again and subscribes with the new address.
- `POST /api/push/subscribe` (`X-Companion: 1`) `{endpoint, p256dh, auth, device, name}`: `device` the install's id
  (a UUID), `name` "iPhone" / "iPad". One per device: the same device again replaces it. The endpoint must be the
  relay's (https, its host alone), the keys a P-256 point (65 bytes) and 16 bytes, base64url. → `{"ok": true}`, or 400
  with why. Kept in `~/.local/state/nightdrive/companion-push.json`, 0600. The app posts it each time it comes to the
  front.
- `DELETE /api/push/subscribe` (`X-Companion: 1`) `{device}` drops it; 200 also when there was none.

A push is Web Push, aes128gcm (RFC 8291) with VAPID (RFC 8292, `sub` the project's address), TTL 4 hours, Urgency
high. Its plaintext is JSON `{title, body, app, task?, open?, remind?, host?}`: `app` is `tasks`, `claude`, `remind`, `forge` or `desktop`, `task` a
task's number, `open` a session's id (or `ask`, `card`), `remind` a reminder's id, `host` its computer's name on the Hub (Through the
Hub, below). A relay's 404 or 410 drops the
subscription. What goes (lib/pushwatch.py, from the
signal bus):

| Signal | title / body | app, task, open |
|---|---|---|
| `task.asking` (a Tasks run's question, or Allow / Deny) | the run's name / the question, or "Asks to use TOOL" | tasks, its number, `run-<sid>` |
| `task.ready` (Claude's tasks_done) | "#N is ready" / the title | tasks, N |
| `session.waiting` (a window's session asks) | its name / "Asks you a question", or "Asks to use TOOL" | claude, its window |
| `session.done` (✅) | its name / its last line | claude, its window |
| `askclaude.answered` (done) | "Ask Claude" / "The answer is ready" | claude, `ask` |
| a confirmation card taken (§ Cards; not a signal: lib/cards.py) | "Claude asks" / "TOOL: Allow or Deny" | claude, `card` |
| `remind.came` | "Reminder" / its text | remind, its id as `remind` |
| `forge.print.done` | "NAME is ready" / "Printed in 2 h 4 min" | forge |
| `forge.print.failed` (not `lost`: it may still be printing) | "NAME failed" / "The print ended: …", or "NAME stopped" | forge |
| `phone.notify` (#6165: a rule's notification with `phone`, Claude's, `notifications send --phone`) | its own | claude (Claude's) or desktop |
| `graphics.stuck` (#5968) | "COMPUTER's graphics have stopped" / what to do | desktop |

Nothing else (Mail, Calendar, the browser's: the phone has its own apps for those). Tasks', Claude's and Forge's go only while
nobody is at the computer: its screen locked, or no input for a minute (logind's idle hint, as Ferry's idle). A
reminder (`remind`) goes to every subscribed device always, also with you at the computer (#4497), and so does a stopped
desktop (`desktop`), which can't say whether anyone is there, and one asked for on the phone (`phone.notify`; at most
10 an hour from each rule and follow-up, 30 from Claude's sessions, lib/askedpush.py). Nothing in Do not disturb (the bus's `dnd`), these included; a stopped
desktop's is the one that is tried again, every minute until it has gone to every phone (lib/stuckpush.py). Forge's come from the computer that follows the print, whose bus has
its signals: one per print (#4578). A print the printer's computer began at its time is the exception: when the computer it
was set on hasn't told its end within 90 s, the printer's computer pushes it itself, as its own server would
(`pushwatch.Outside`, only when it would go now), and the other's done or failed then carry `told_by` and `told_to`, the
devices reached, and go only to its other devices (plugins/forge/lib/ends.py, #4981). A permission's notification names the tool, never its command: the lock screen shows it.

### What is in front

A device gets no notification of an answer it is showing (#6092, `lib/front.py`). Before the push of a `task.*`,
`session.*` or `askclaude.answered` signal, or of a confirmation card, the computer asks the pages open on each subscribed device what they have in
front, and leaves out the devices that show it. A subscription keeps its device's Tailscale node (`node`, from
`X-Forwarded-For`), the one its page's stream has.

- On `GET /api/events`: `event: front`, `{ "id": 7 }`.
  For a confirmation card, asked about as it is offered and not yet drawn, also `"soon": "card:<id>"` (#6112): the page
  answers once the card is on the screen, or after 2.2 s (at once when the page is hidden).
- The page answers `POST /api/front` (`X-Companion: 1`) `{ "id": 7, "front": ["ask:<id>"] }` → `{"ok": true}`: `ask:` and
  a conversation, `session:` and a session's id, `task:` and a number, `card:` and a card's id; `[]` when the page is hidden or something covers
  the conversation (web/front.js).

No answer in 2.5 s (the app in the background, the phone locked, an older page) counts as not shown, and the push goes.

### A reminder's buttons

A reminder's notification has the desktop banner's buttons (#4498): Done, and Later's 15 min, 1 h and Tomorrow 9:00
(the app's `remind` category; the watch shows them too). A press doesn't open the app: it sends, in the background,

| Request | Body | Runs |
| --- | --- | --- |
| `POST /api/remind/ID/done` | | `remind done ID` |
| `POST /api/remind/ID/later` | `{ "choice": "15" }`, `"60"` or `"tomorrow"` | `remind later ID CHOICE` |

with `X-Companion: 1`, as the app's own request (lib/remindapi.py). The reminder's banner leaves the desktop too. →
`{ ok: true, reminder: { id, message, at } }` (`at` Later's time); 404 `No open reminder …` when it is neither open nor waiting for the unlock
(done on the desktop, or another device's press came first: the app says nothing; a computer without the request
answers 404 `No such request`), 400 for a bad id or choice, 500 when remind failed (a Later whose timer didn't
start: it stays open). The app says a failure in a notification of its own. The demo answers any id.

### Through the Hub

Where the Hub's reminders are on (`nightdrive hub setup … rules on`, docs/hub.md, #5733), a reminder its computer hasn't
told a minute past its time comes from the Hub's machine instead (config/hub/rules), and its Done and Later can go
there when the computer doesn't answer. Every such push is the same one, signed with that computer's key: title, body,
`app`, `remind`, and `host`, which a push has only where the Hub takes the answers.

The Hub's collection `remind`, JSON files each written by one side only (config/signals/remind_hub.py):

| File | By | What |
| --- | --- | --- |
| `service.json` | `rules on` | `{on, hub, service, code, setup, rules?, ha?}`: the service is there: on which Hub (its id), and which one tells; `rules` 1: it runs rules; `ha` `{service, code}`: the one with Home Assistant (`rules ha on`) |
| `push/HOST.json` | the computer | `{key, subs}`: its push key and its phones |
| `waiting/HOST/ID.json` | the computer | `{id, at, message}`: a reminder that waits, gone once told or cancelled; one on a location has `on` (`arrive`, `leave`), `place` and `since` for `at` |
| `sent/HOST/ID.json` | the service | `{id, at, sent, to}`: told for the time `at`, to these devices |
| `answers/HOST/ID.json` | a phone | the answer, below |
| `rules/HOST/ID.json` | the computer | a rule marked for the Hub, whole (docs/signals.md › On the Hub) |
| `ran/HOST/ID.json` | the service | `{id, at?, error?, holds?}`: when that rule last ran; `holds`: the entities a `for` has fired for and that haven't changed since |
| `came/HOST.json` | the computer | the phone's crossings it heard itself, while a rule there waits for one |
| `places/HOST/DEVICE.json` | a phone | its arrivals and leavings: Places, below |

The phone reads `service.json` first: `on`, and its `hub` the Hub that answers, or nobody would read the answer.
An answer is written over the one there, if any (the Hub's `PUT` with `base`; on a `409` again with its version, unless
the answer there has a newer `made`):

```json
{ "id": "a1b2c3d4", "action": "later", "at": 1798000200, "message": "Tea", "made": 1797999300 }
```

- `action`: `done`, or `later` with `at`, the new time in Unix seconds as the phone counts it (now + 15 or 60 min,
  tomorrow at 9:00 by its clock; at most 8 days ahead).
- `made`: when it was pressed, Unix seconds. It answers the reminder as it had come to the phone by then, also one that
  still waits on the computer for the unlock: one put off or set again on the computer after that is left alone.
- `message`: the notification's body, which the service tells at Later's time if the computer still sleeps.

The computer does it at its next sync, a late reminder's before that is shown, and deletes the file
(`remind answers`). `HOST` and `ID` are `[A-Za-z0-9_-]{1,64}`; a file that isn't an answer is deleted.

## Places

The app tells when the phone comes to one of the user's places or leaves it (docs/reminders.md › Locations, #5790), so "when
I come home" comes with the computer at home all along. It watches a circle around each place itself (iOS's region
monitoring), off until the user turns it on. Only the crossing leaves the phone, never its position; the one position
it sends is a place's centre, when the user presses *Set to where I am now*. `lib/placesapi.py`, over `places`.

`GET /api/places` →

```json
{ "host": "laptop-2343653c", "hub": "<the Hub's id, or null>", "key": "<64 hex digits>",
  "places": [ { "place": "home", "centre": { "lat": 60.1699, "lon": 24.9384, "radius": 150 } },
              { "place": "work", "centre": null } ] }
```

`radius` is in metres. A place without a centre isn't watched. 404 on a computer before this. The app asks when it comes
to the front, and keeps the last answer for the background.

| Request (`X-Companion: 1`) | Body | |
| --- | --- | --- |
| `POST /api/places/centre` | `{place, lat, lon, radius?}`, or `{place, centre: null}` | sets a place's circle (radius 50–5000 m, else the one it has or 150), or takes it off. A new name makes a place. → `{ok, place, centre, created}` |
| `POST /api/places/watch` | `{device, name, places: [{place, here}]}` | everything the phone watches now, in place of its last list, and whether it is inside each circle. Tells nothing. `[]` when the user turns it off. → `{ok, watching: [names]}` |
| `POST /api/places/event` | `{device, place, event, made, left?}` | one crossing. → `{ok, place, event, told}` |

- `device`: the install's id, as in Push; `name` "iPhone".
- Send `watch` after turning it on, after each change of the list or of a circle (a changed one is forgotten here until
  then), and when the app comes to the front (a phone not heard of in 14 days is forgotten here). It puts right what the
  computer has wrong, untold; a crossing still on its way counts when it comes.
- `event`: `arrive` or `leave`. `made`: when it happened, Unix seconds. Sending one again is harmless: one no newer than
  the last known does nothing.
- `left`, on an arrival: when the phone last went out of this circle, if it knows. The computer may have been off then,
  and else takes the phone for one that never went.
- `told: false` is no error: known already, told by the computer's Wi-Fi within 15 minutes or by the computer that noticed
  the phone on its network, or back in under 10 minutes.
- 400 with why for a bad body, 404 for a place that is gone or has no circle (drop the event, ask for the list again),
  500 when it failed here, as before the desktop's session is up (send it again, or by the Hub).

A told crossing is the signal `place.arrive` or `place.leave` with `by` `phone`, and where the phone is, the state
`place.phone`.

**With the computer off** (no answer, or 5xx), the event goes to the Hub, if `hub` is the id of the one the app has: the
file `places/HOST/DEVICE.json` of its collection `remind`, `HOST` being `host` above and `DEVICE` the device. It needs
no `service.json`. Where the Hub's reminders are on, the service there tells the reminders and runs the rules that wait for
it; the computer still does the rest.

```json
{ "device": "<the install's id>",
  "places": { "home": { "event": "arrive", "made": 1798000200, "left": 1797996600, "mac": "<64 hex digits>" } } }
```

`mac` says that the phone wrote it, as others sync that collection too: HMAC-SHA256, in hex, with `key` above (its 32
bytes), of these lines joined by `\n`: `nightdrive-place-1`, the device, the place, the event, `made`, and `left` (empty
without one). The computer drops a crossing without it. The service there can't check it (it has no key): it only does
what a file in that collection could tell it to anyway.

It has each place's latest crossing that the computer hasn't answered, and is written over whole (`PUT` with `base`; on a
`409` again with the version there). The computer does what is in it at its next sync and deletes it. A crossing over a
day old changes only where the phone is. With neither in reach the app keeps the latest crossing of each place and
tries again when it next can (the next crossing, the app opened).

## The app's copy

The app keeps a copy of this page and opens it from there, so it opens with the computer off too (#4071).
`GET /api/app/manifest` (`lib/webfiles.py`) lists every file the page loads, by the address it is served at, and the
headers they are served with:

```json
{ "version": "9bfed7045671ca53", "index": "index.html",
  "files": { "app.js": { "sha256": "…", "size": 2410, "type": "text/javascript; charset=utf-8" },
             "fonts/inter": { "sha256": "…", "size": 875000, "type": "font/ttf" } },
  "headers": { "Content-Security-Policy": "…", "X-Frame-Options": "DENY" } }
```

`version` is a hash of all the files' hashes and the headers, and the state's `web` is the same: a page whose files are older than the
computer's offers to reload. The app fetches only the files whose hash changed, from their own addresses (`/app.js`,
`/fonts/inter`), checks each against its hash and replaces its copy whole, or keeps the old one (a file changed
meanwhile: the next look fetches it). It looks when it opens, when it is back in front, when the page loads (its own
Reload: bridge 4) and while the computer is off, every 10 s while the page asks for it. An app before bridge 4 doesn't
look on a reload, so there the page's Reload, while its copy (`/app/info`'s `web`) is still older than the state's,
opens the computer's own page instead (`https://<host>:<port>/`, from its origin; web/reload.js, #4214). The place to
come back to is in the tab's sessionStorage over the load (web/returnto.js, #6129), and on that way, as the other
origin has a storage of its own, in the address's fragment (`#return=…`), which no request carries and the page takes
away as it reads it. A computer without the manifest (404: a Nightdrive before it) has its page opened from itself, as
before.

The page's address in the app is `nightdrive://<host>-<port>/` (an origin per computer, so each keeps its own storage):
- its files come from the copy, with the manifest's headers, so the Content-Security-Policy holds there too;
- `/api/…` (GET, HEAD, POST; no `.`, `..` or empty part) goes on to the same path on the computer, with only
  `Content-Type`, `X-Companion`, `Range`, `Accept` and `Last-Event-ID` of the page's headers: `X-Companion` is the
  page's own, never added by the app. The answer streams back as it comes (the event stream, a video's ranges). While
  the computer doesn't answer, `503 {"error": "<computer> isn't on"}` at once;
- `GET /app/info` is the app's own answer: `{ "web": "<the copy's version>", "host": "laptop", "seen": 1796199610366 }`,
  `seen` being when the computer last answered (epoch ms) or `null`.

With the computer gone (the stream failing from the start, or for 10 s), the page dims Sessions (its card too),
Dictate, Actions and the bar's usage and Away, with no words over them: the home's badge says it with its red dot, a phone's view with a mark by its name (`web/off.js`,
#4391). A tap on a dimmed home tile (Sessions, Now playing, Desktop) only says *<computer> is off* in a toast, and
a tile with nothing to show from before says so in its content's place. It keeps the
last state's theme, name and actions in `localStorage`, so a page opened with the computer off has its colours and slots.

## The snapshot

The app shows the sessions as the computer last left them while it is off (#4073). When a Hub is joined (`nightdrive hub
join`), the server writes `companion/<host>/sessions.json` there (`lib/snapshot.py`, the Hub's own collection, which
the computers' sync leaves alone):

```json
{ "format": 1, "host": "laptop", "at": 1796199610366,
  "sessions": [{ "id": "0x5d1e", "project": "mail", "name": "Thread sort order", "state": "waiting", "asks": "",
                 "last": "…", "question": { "questions": [{ "question": "…", "header": "Order", "options": [ … ] }] } }] }
```

`at` is when the sessions were read (epoch ms). A session has the state's fields the tiles show (`id`, `project`,
`name`, `topic`, `task`, `run`, `pm`, `state`, `since`, `started`, `done`, `asks`, `parentTask`, `parentTitle`, `last`
cut to 400 characters, and `permission` as `{tool, what}` or `question` without its `request`): no request id that
answers it, no folder and no Review text, which may hold a file's content. It is written within seconds when a session's state or question changes (at most every 5 s, and 20 times in 20 minutes), at
most once a minute when only its last line does, and every 10 minutes when nothing does (so `at` says how fresh it is
after a crash). With nobody watching, it looks once a minute for this alone, and when `session.status` passes on the
signal bus (`lib/sessionsignals.py`).

Before a shutdown the server writes a fresh look while a logind delay inhibitor holds it (`lib/sleepwatch.py`, only while a
Hub is joined), and the last look when it stops. A sleep takes the network down as logind tells of it, so Nightdrive's own
Sleep (`nightdrive power sleep`) asks for the snapshot first, through `$XDG_RUNTIME_DIR/nightdrive/companion-sleep.sock`
(`lib/sleepsave.py`: connect, one line back once it is written or can't be), for 1.5 s at most. After a lid close the Hub
has what was written before it, and the inhibitor goes at once with the network. A look without Hyprland's answer (gone at
logout) isn't written, so the windows' sessions don't read as ended.

The app syncs the collection read only and answers `GET /app/snapshot/<host>` from its copy (404 when it has none).
With the computer off, the page (`web/snapshot.js`) shows those tiles in place of Sessions, dimmed and without
buttons, under *As it was at 14:32*; a Tasks run's tile fires `nightdrive:open-task`
(`{number}`, cancelable), which the Tasks view (`web/tasks.js`) takes: it opens with the task over it, read from the
app's copy first when the copy doesn't have it yet. Back on, the live tiles return.

## The calendar copy

The home's Today tile with the computer off (#4285). While a Hub is joined and the Calendar plugin is on, the server
writes `companion/<host>/calendar.json` there (`lib/calendarcopy.py`, beside the sessions' snapshot):

```json
{ "format": 1, "host": "laptop", "at": 1796199610366, "installed": true, "from": "2026-12-03", "to": "2026-12-05",
  "events": [{ "title": "Stand-up", "start": "2026-12-03T09:00", "end": "2026-12-03T09:15", "all_day": false,
               "location": "", "calendar_name": "Work", "color": "#4C8BF5", "meeting": null }] }
```

It is `GET /api/calendar/today`'s answer with `at`, when the events were read (epoch ms): the same fields, so no notes,
ids or reminders. It is written when the events change (`calendar.event.*` heard, a sync's end: looked at every 30 s),
when the day turns, every hour when nothing changes (so `at` stays fresh), and before sleep or shutdown, with the
snapshot (a lid close leaves no time for it). Nothing is written without a Hub or the Calendar plugin.

The app answers `GET /app/calendar/<host>` from its copy of the collection (404 when it has none). With the computer
off, the tile and the Today view (`web/todayevents.js`) show it, or the page's own last answer if newer, dimmed with *As it was at 14:32* at its
foot; with neither, the calendar's icon.

## The microphone

With the lid closed, the computer's dictation key listens through the app instead of the built-in microphone
(`lib/mic.py`, Dashboard #3173). The state has `"mic": { "wanted": true }` while the lid is closed.

A page in the app (bridge 2 and later) names itself with a random id per load, `DEVICE` (`app-<uuid>`), opens its stream
as `GET /api/events?mic=DEVICE`, and says it is ready while it is shown:

| Request | Body | Does |
| --- | --- | --- |
| `POST /api/mic` | `{ "device": "…", "name": "iPad", "ready": true }` | Ready (every 10 s while shown; it lapses after 25 s), or `false` when hidden |
| `POST /api/mic/event` | `{ "device": "…", "id": 3, "type": "started" \| "error" \| "text", "text": "…", "error": "…" }` | The app's answer about dictation `id` |

The server sends commands on that stream alone (its newest, if the page opened another), as `event: mic` with
`{ "op": "start" | "stop" | "abort", "id": 3 }`. On `start` the page listens (`remote`) and posts `started`, or `error`
when it can't; on `stop` it hears 0.4 s more, then posts `text`, its words (also after an error once it listened). On
`abort` it drops them and posts nothing.

The computer's side is `companion mic start | stop [ID] | abort | status [--json]` (`bin/companion`), over a Unix socket
only this user's processes may use (`lib/mic_socket.py`). `start` uses the device ready most recently and returns once it
listens; it gives up after 2.5 s (aborting it) and `hypr/scripts/dictate` then uses the computer's own microphone. `stop`
waits up to 8 s for the words. Meanwhile the server keeps `$XDG_RUNTIME_DIR/dictate-remote` (`waiting NAME`, `listening
NAME`, `transcribing NAME`) for the dictation card (`quickshell/Dictation.qml`).

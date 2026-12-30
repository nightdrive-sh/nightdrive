# Claude sessions and the bottom bar

Your Claude Code sessions are in three places: the Claude menu in the top bar, the bottom bar, and Launcher › Sessions.
For what Claude may do on your desktop, see [Claude and your desktop](claude.md).

## The Claude menu

The robot in the top bar opens your sessions and your plan's usage limits. It reads the limits with Claude Code's own
sign-in, so Claude Code must have been run once.

![The Claude menu: three sessions, one of them working, then the 5-hour session's, the week's and Opus's usage with when each resets](screenshots/claude-menu.jpg)

- **A red dot** on the robot: a session is asking you something, or finished while you were elsewhere. A click on the
  session goes to its window.
- **A right click** picks what shows beside the robot: the 5-hour or weekly usage as a number or a thin bar, the number
  of sessions, or nothing.
- **runs out Tue** after Weekly's reset: at your pace the week's limit ends before it. It needs half a day of use first,
  and then goes by your earlier weeks (`~/.local/state/nightdrive/claude-usage`).
- **Tokens**: a bar for each of the last 7 days, today at the right; point at one for its count. It is what this
  account's sessions on this computer sent, received and wrote to the cache. Cache reads aren't in it, as they are many
  times the rest.

## The bottom bar

Every session in a row at the bottom of the main screen, with your quick tasks and Ask Claude at the right end. Windows
make room for it, and it stays when there are no sessions, as long as it has something else to show.

A click on **Ask Claude** opens it at the bottom centre of the screen, or closes it. Files dragged onto it (from Files, Mail, anywhere) open
it with them attached, ready for your question ([Ask Claude](claude.md#ask-about-a-window-a-picture-or-a-file)).
Its robot looks about while Claude works with Ask Claude closed, and turns red once it has answered; a click opens the
answer.

Settings › Appearance › Bottom bar (or Launcher › Settings › Bottom bar) turns the bar, each of its parts and its sound on or off. A part whose program isn't
installed (Claude Code, Tasks) doesn't show. **New session button** is the + after the sessions: off, new ones start from the Claude menu or the launcher.

### What a session shows

| Mark | The session |
|---|---|
| Red question mark | asks you something |
| Orange shield | waits for your permission; red after 3 minutes |
| Green check | finished: its last reply ends on a ✅ line |
| A time | how long its turn has run or it has waited for you, from 30 minutes on; orange past an hour of work, when it is likely stuck |
| `in #N` | a run inside task #N, while that task's own run waits hidden |

A click goes to the session's window. A soft sound tells when one starts to ask (rising) or finishes (falling), but not
for the window you're in, nor in Do Not Disturb.
A task's session leaves the bar as you mark the task done in Tasks, and is back if you open it again.

### The order

Sessions go in the order of their workspaces, and on one workspace by window, left to right and top to bottom. A dot
separates the groups. When they don't all fit, names shorten and then go, leaving the icons; past that the last ones are
behind **+N**, which opens Launcher › Sessions. One that asks you something stays in the bar the longest.

A session that opened others with `nightdrive ask` is a **lead**: it has a bot and a bold name, and the ones it opened
follow it. It stays a lead once they have closed. A project manager whose project has an icon in Tasks shows that icon
instead. A session working on a project's task follows its project manager whoever opened it.

### Keys

They work with the bar off too.

| Keys | Goes to |
|---|---|
| Hyper ← / → | the previous / next session |
| Hyper ↑ / ↓ | the previous / next lead |
| Hyper 1 … 9 | the first … ninth session; a digit you gave an app in App shortcuts or your own config stays the app's |

### New sessions and quick tasks

- **+** after the last session lists today's tasks in Tasks and **New session**. A click on a task starts it, as its Do
  task does; one already in the bar opens its page. The list takes at most half the screen's height and scrolls.
  `qs ipc call sessionsbar newMenu` opens it, with the + turned off too while the bar shows.
- **Quick tasks** (Tasks › Quick tasks: a notification you put off with Later, a step of yours on a task) have an icon
  each left of Ask Claude, five and then **+N**. Hover shows its whole text, a click opens it, a right
  click clears it.

## Launcher › Sessions

All of them, the closed ones too. The running ones come first, and Enter goes to the window. Then the rest, the newest
first: Enter opens a terminal in the session's folder and goes on with the conversation, on its account. Typing searches
names, folders and task numbers (`#3120` or `3120`). `nightdrive sessions` is the same list in a terminal
([Commands](commands.md#claude)).

## When Claude Code waits for you

A notification says which session it is and what it wants. A permission request can be answered right there (**Allow**,
**Deny**) when the notification shows all it allows. A long command, one run outside the sandbox, a file edit or an MCP
tool gets **Review** instead, which goes to its session.

While you can see the bottom bar with its sessions, it does the telling: the session gets its mark and no notification,
and none goes to the history. [Companion](companion.md) still gets the question or the request. The bar doesn't count as
seen under a fullscreen window or the drawer, or when you're away from the computer.

A session opened in the background with the bar showing, or from the window you're in, gets no notification that it
opened.

## A project manager's space

A session named *… Project Manager* or *… PM* (`claude -n`) gets a workspace of its own. So does a background session
(`claude --bg`), in the window that shows it with `claude agents`.

- **Its place** is the left column, full height and half the width. Started on a workspace with other windows, it moves
  to the first empty one. Alone, once its sessions have closed, it fills the width. Restarted, it goes back to its space
  by its name.
- **The sessions it opens** with `nightdrive ask --background` open on the right as one group of tabs. A new one is the
  last tab, behind the one shown, and the keyboard stays where you are. A click, ⌃⌥⌘ ← / → or the Hyper keys above
  switch between them.
- **Nothing else joins the group**: another window opened there is a tile beside it.
- **Moving the manager** to another workspace, alone or with ⌘⌥⇧ + a number, makes that one its space, and its sessions
  open there whichever workspace you're on.
- **Moving a session** away with ⌘⇧ + a number or ⌘⇧D takes it out of the group. Back from the drawer, it rejoins it.

Other workspaces, and sessions no manager opened, work as usual. On any workspace, a window a Claude session opens
itself (a test terminal, an app's preview) is a tile that never takes the keyboard: click it.

## Two Claude accounts

An account is a Claude Code config dir (`CLAUDE_CONFIG_DIR`). `~/.claude` and every `~/.claude-*` you have signed in to
are found by themselves. The second one gets a Claude icon of its own in the top bar, with its own sessions, **New
session**, usage and right-click setting.

To name an account, or add a config dir kept elsewhere, list them in `~/.config/nightdrive/claude-accounts`, the dir and
then the name:

```
~/.claude-work work
```

Without a name, `~/.claude-work` is *work*. `nightdrive claude accounts` shows what it found.

### Turning an account off

An account you don't use for now (its subscription has lapsed) can be turned off: its bar icon goes, it isn't offered
where an account is chosen (New session, Tasks), and its usage isn't fetched. Its sign-in and history stay, and its old
sessions still open. **Turn this account off** in its Claude menu, or `nightdrive claude accounts off NAME`; back on in
Settings › Claude › Accounts, or `nightdrive claude accounts on NAME`. The default account is always on. A project or
run set to use one that is off runs on the default instead. The choice syncs to your other computers.

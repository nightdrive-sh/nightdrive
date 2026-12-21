# Inbox

The messages Claude's sessions and apps leave for you to look at when you have time, in a window: a "done, have a look"
with screenshots, a summary of what changed, a build to start. Newest first, the unread ones marked, with who left each
one, so you can go back to the session. The messages themselves are Nightdrive's ([Inbox](../../docs/inbox.md)): a
session can leave one whether this window is installed or not.

![Inbox: five messages from Claude's sessions and apps, one open with its buttons and two header pictures](inbox.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Inbox's keys. Mail's where they mean the same, so one hand works both |
| ↑ ↓ or `j` `k` | Move in the list (`gg` ⇧G or `Home` `End`: the newest, the oldest) |
| `/` or ⌘F | Search the titles, text and senders. `Enter` or ↓ to the messages, `Esc` back to every one |
| `s` | Select the message and go on to the next, as in Files and Mail; `j` `k` then keep what is selected. `Esc` lets go |
| ⌘A, ⇧↑ ⇧↓ | Select every message shown; select from the open one up or down. ⇧-click selects a range, Ctrl-click one more or one less, `Esc` only one again |
| `a` | Archive: out of the way, kept in Archive (there: back to the inbox). ⌘Z in the notice undoes it |
| `u` ⇧U | Mark read or unread; mark every message shown read |
| `d` (⌘⌫) | Delete the message and its files for good, after asking |
| ⌥1 … ⌥8 | Press the message's buttons in order |
| `S`, `t` | Go to the session that left it; open its task |
| ⇧T | Make a task of it in Tasks; once made, open that task |
| `i` | Its first picture over the whole window: ← → the others, `Esc` back, `o` in the image viewer |
| `p`, ← → | Play or pause its sound file; play the one before or after, to compare a few |
| `1`–`3` or Ctrl+↑ Ctrl+↓ | Inbox, Unread, Archive |
| `h` (← when the message has no sounds), `Tab` | Keys to the sidebar: `j` `k` or `1`–`3` pick, `l` ⏎ → or `Esc` back to the messages |
| `Space` ⇧Space | Scroll the message |
| ⌘B | Hide or show the sidebars |

- With several selected, `a`, `u` and `d` act on them all: `u` marks them read, or unread when they all are read.
- A message is marked read once it has been open a moment, so moving past one with the arrows leaves it unread. In Unread the open one stays in the list until you move on; one you mark unread (`u`) stays unread while it is open.
- Pictures show large, two side by side where there is room (a before and an after); a click shows one over the window. Sound files (ogg, wav, mp3, m4a, flac, opus) come next, each with Play, its length and a Copy button for its name; one plays at a time, so starting another stops it. Other files are listed under them, and a click on a file's row opens it in its app.
- A button that runs a command shows the whole command while the pointer is on it. Pressing it only shows a card with the command and the folder it runs in; `Enter` there runs it, in the background, its output in `~/.local/state/nightdrive/inbox-runs/`. Nothing runs by itself.
- A message from neither a Claude session nor an app (a terminal, a script) has its sender in red: nothing says who left it, so look at its buttons first.
- A task run's **Try** opens its change from the run's worktree, beside what runs now (several things to try: a menu asks which), as the task's Try in Tasks. **Land** shows the commits and where they go (its project's branch, `dev` in Nightdrive), and `Enter` lands them as Claude's `tasks_land` does: rebased, never pushed, `tasks unland N` takes it back. Once landed, the button says *Landed in dev* and does nothing.
- **Make a task** opens Tasks' New task with the message's title: pick its project, and the task gets the message's text as its note and its pictures as attachments. *Archive the message* there (on unless you turn it off) archives it once the task is added; the message keeps the task's number as a button (*Made #N*) that opens it.
- The task button opens the task at the address in `~/.config/nightdrive/inbox.json` (`{"task_url": "https://…/tasks/{n}"}`); without one, it copies the task's number.
- Below 960 px the sidebar hides (`Tab` or the button by the list's title shows it), the search is a button there too (`/`, ⌘F) and a narrow list leaves out the files' and buttons' glyphs; below 720 px the list and the message take turns: `Enter`, `o` `l` or → opens the message, `Esc`, `h` or ← goes back to the list (← → play the sounds while a message with sounds is open).

## In a terminal

| Command | What it does |
| --- | --- |
| `inbox` | Open the window |
| `inbox show ID` | The window on that message (an id or its last four characters) |

The messages are `nightdrive inbox`'s: `post`, `list` (`--search`), `show`, `read`, `archive`, `delete` and
`press` (docs/inbox.md).

With a [Hub](../../docs/hub.md), every computer's messages are here, read and archived alike everywhere; one left on
another computer names it after its sender, and its buttons that act there are dimmed.

Needs: nothing to set up
Keys: Hyper I

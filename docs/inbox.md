# Inbox

Inbox keeps messages for you to look at when you have time: Claude's "done, have a look" with screenshots, a summary of
what changed, a checklist to try, a build to start. A notification says something needs you now and is soon gone; a
message in Inbox makes no sound and pops nothing up, and waits until you read or archive it. Something with a date
belongs in Tasks instead.

Any Claude Code session can leave one, in any project and on any of your Claude accounts, with Nightdrive's tools on
(`inbox_post`; Settings › Claude › Access › Inbox). You don't have to ask: tell a session "leave the results in my
Inbox", or let a long piece of work end there. The session is named as the sender by itself, with its folder, its
account and the task number in its name, so you can go back to it. Apps and scripts can leave messages too.

A message has a title, text (Markdown: headings, lists, bold and italic, `code` and code blocks, quotes, links and
pipe tables), files (pictures, a diff, a log) copied in so they stay as they were, and buttons: open a
file or folder, open a web address, run a command, go to a session, open a task (in Tasks), and try or land a task
run's change (Tasks' Try and Land, from its message). A button that runs a command shows the whole command and the
folder it runs in, and runs only after you confirm it; Land shows the commits and where they go first, and once they
have landed it says so and does nothing. Nothing in Inbox runs by itself. A
session can add to a message it left (the build is ready, here's its button); it then comes back as unread.

## The window

Inbox (one of Nightdrive's apps, `inbox`; plugins/inbox/README.md) shows the messages newest first, the unread ones
marked, grouped by the project, session or app that left them, with their text, pictures large, sound files to play and buttons. The task
button opens the task in Tasks, else `task_url` from `~/.config/nightdrive/inbox.json` (`{"task_url": "https://…/tasks/{n}"}`), else copies
the number. **Make a task** (`⇧T`) opens Tasks' New task with the message's title: pick its project, and the task gets
the message's text as its note and its pictures as attachments. The message then shows the task's number, and is
archived too unless you turn off *Archive the message* there.

The top bar shows a mailbox: its flag up and a red dot while some are unread, its flag down once all are read (Settings › Top bar › Items
hides it). A click opens its menu: how many are unread, the newest messages, unread ones marked; a click on one opens Inbox on it, and Open
Inbox the whole window. Nothing more: no sound, no pop-up.

## The command

```
nightdrive inbox post TITLE [--body TEXT|-] [--attach FILE]… [--action KIND LABEL VALUE]… [--task N] [--app NAME]
nightdrive inbox list [--unread [--keep ID]|--archived|--all] [--mine] [--search WORDS]      show ID      count
nightdrive inbox read ID…|--all [--unread]      archive ID… [--undo]      update ID …      delete ID…
nightdrive inbox press ID N|session|task|make|made [--yes] [--target T] [--seen JSON]      made ID N [--archive]
```

Each takes `--json`. An id may be shortened to its last four characters. A button is `--action open|url|run|session|task|try|land
LABEL VALUE`, e.g. `--action run "Start the game" "godot --path ."` (run from `--dir`, default the current folder).
`count --json` gives the unread ones and the total. `press` does what a button does (N: 0 the first), or goes to
the sender's session or task, `make` and `made` Make a task and the task made; `made` gives a message the task made from
it (Tasks does, `--archive` archives it too); a run button only with `--yes`, and a land one too (without it, `press` gives the commits
that would land); a try one with several things to try lists them, `--target` picks one. `--seen` is the button as `show --json` gave it: `press` refuses if it has changed since. An app names itself with `--app NAME`; a message from neither a Claude session nor an app is marked as such.

Files can come from your home folder or `/tmp`, up to 10 per message and 25 MB each, and never hidden ones (`~/.ssh`,
`.env`). The messages are in `~/.local/share/nightdrive/inbox`, one folder each; an archived one says so in its
`message.json` (`archived_at`).

With a [Hub](hub.md), every computer's messages are on every computer, and read or archived on one is read or
archived on all. A message left on another computer has its name after the sender (*Claude · laptop*); its buttons
that act on that computer (open, run, session, Try, Land) are dimmed there and only say where they work, while a
task's and an address's work anywhere.

On the signal bus ([signals.md](signals.md)) a message sends `inbox.new`, `inbox.updated`, `inbox.read` (once) and
`inbox.archived`, with its id, title, sender and task but never its text, so a rule can act on them.

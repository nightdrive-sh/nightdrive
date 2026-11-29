# Tasks

Your tasks, kept on your computer: Today, Upcoming and your lists in a window of their own, and a notification when one
comes due, with Done and Later. You add, edit and tick them off in the window; Claude adds and changes them too (Settings ›
Claude › Access › Tasks).

## Using it

| Keys | |
| --- | --- |
| `?` | Tasks' keys |
| `n` | New task (also New, or `tasks new [LIST]`): ⏎ or Ctrl+⏎ adds it, Tab the next field, ← → another list |
| ⏎ or `e` | Edit the picked task (a double click too): Ctrl+⏎ saves |
| Space | Done (a click on its circle too); in Done, open again. The circle shows it at once and the task leaves after 2 s: press again by then to call it off |
| `c` | Copy the picked task's note, to paste it elsewhere (also Copy text under it) |
| Delete | To the trash |
| ⌘Z | Undo the last change (also Undo in the message at the top) |
| ↑ ↓ or `j` `k` | Move in the list; the picked task shows its whole note |
| ⌥↑ ⌥↓ | Move the picked task up or down in its list (or drag it there) |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A row of the sidebar |
| `Tab` | Keys between the sidebar and the tasks |
| ⇧N | New list (also + by the sidebar's title) |
| F2 | Rename the list on show (also Rename) |
| Delete in the sidebar | Delete the list (also Delete): its tasks go to the trash with it, and Undo brings it all back |
| `/` or ⌘F | Search every list, by the words in a task's title or note (also `tasks search [WORDS]`): ⏎ or ↓ to the tasks found, Esc ends it |
| ⌘B | Hide or show the sidebar |
| ⌘R | Read the tasks again |

- A new task's due is a day and a time, either may stay empty: `today`, `fri`, `+3d` or a date the way Settings › Region writes it (`5.11.2026`, `11/5/2026`), and `9:30`, `930`, `14` or `3pm` (`3:30 PM`). A click into the day, its calendar glyph or ↓ opens a month to pick from: ← → a day, ↑ ↓ a week, PgUp PgDn a month, ⏎ picks, Esc closes it. The panel says how it reads them as you type. A new task goes in the list you're looking at, else the one you used last. In an edit, another list moves the task there, and only what you changed is written: what another app set (a low priority, its own fields) stays.
- A list shows its tasks in your own order: a new one comes last, and ⌥↑ ⌥↓ or a drag puts one elsewhere. Today has what is due today and what is late (in red); Upcoming every task with a date, under the next 7 days one by one, then Later; Done the last 100 done. The window, the notifications and `tasks list` write when a task is due the way Settings › Region does (`Fri 6.11. 9:30`; `Fri 11/6 9:30 AM` in the US).
- A task due on a day without a time is notified at 9:00 that day. Later moves it on an hour, or a day without a time, and it comes again then. Done ticks it off. The notification is Nightdrive's default rule for `task.due`: `nightdrive rules mute default:task.due` turns it off, and a rule of your own can replace it (docs/signals.md).
- Ask Claude: "remind me to call the dentist tomorrow at 10", "what's due this week?", "move the bread to Saturday", "make a list for the trip". Every change Claude makes shows a notification with Undo. A code, PIN or password in a task reaches Claude hidden (`[code hidden]`), unless Access › Tasks › *Codes, card numbers and passwords* is on.

## In a terminal

`tasks help` lists the commands: `tasks add "Buy milk" --due today --list Shopping`, `tasks list --view upcoming`, `tasks list --query milk`, `tasks
edit ID --due fri --list Home` (`--no-due` takes the date away), `tasks done ID` (`tasks undone ID` opens it again), `tasks move ID --to up` (`down`, `top`, `bottom`, or `--before ID`, `--after ID`), `tasks snooze ID --until "tomorrow 9:00"`, `tasks trash ID`, `tasks list-new
Shopping`, `tasks list-rename Shopping Groceries`, `tasks list-remove Groceries` (`--with-tasks` for one that has tasks). A due is `[DAY] [TIME]`: the day `today`, `tomorrow`,
`mon` … `sun` (the next one), `2026-11-05`, `+3d` or a date the way Settings › Region writes it (`5.11.`, `11/5/2027`), the time `9:30`, `930`, `14` or `3pm` (alone: the next such time);
or `+30m`, `+2h`. `tasks when "fri 930"` shows how one reads. `--json` gives what Claude reads.

A task has a number (`#42`) once it is added, and every command takes it in place of the ID (`tasks show 42`). `tasks add
--parent 42 TITLE` puts a task inside another (`tasks edit ID --parent ""` takes it out); `tasks edit ID --note-file FILE`
(`-` for stdin) writes a long note.

## TasksNew (in the works)

`tasksnew` opens the new window being built beside this one (`tasksnew/PLAN.md`): the same tasks, which Claude plans and
does inside the window, without a terminal, their conversation on the task's page. `tasks folder LIST PATH` sets where
Claude works on a list's tasks on this computer, `tasks start ID` runs a turn of its session (`--plan`: Create plan; a
systemd unit, so it goes on when the window closes), `tasks say ID TEXT` writes to it (while a turn runs, for the next
one), `tasks stop ID` ends a turn, `tasks terminal ID` opens the session in a terminal, `tasks thread ID` shows what
was said and `tasks runs` what runs. Claude works in auto permission mode; what it would still ask waits on the task's
page with Allow and Deny (`tasks permit ID allow|deny`), and the task shows in Needs you until you answer. The sessions
bar lists the runs (a turn running or asking, or one that ended in the last 8 hours on an open task); a click opens the
task. `tasks import-dashboard FILE` takes a Dashboard `todo_list` JSON in as a list of its own
(`--list NAME`, Dashboard by default), with its numbers, to try it on real work.

To try it apart from your own tasks, give it a tasks folder of its own: `NIGHTDRIVE_TASKS_DIR=~/.local/share/nightdrive/tasks-test
XDG_STATE_HOME=~/.local/state/tasks-test NIGHTDRIVE_TASKS_NO_SIGNALS=1 tasksnew` (and the same for `tasks`). The Hub syncs only
`~/.local/share/nightdrive/tasks` and its trash, and the last variable keeps its changes off the signal bus and your rules.
A narrow window hides the sidebar (⌘B shows it) and puts the note and Claude's conversation on a switch.
On a task (or the picked one in a list), `e` writes the note as Markdown (⌘S saves), `w` sets its due and priority
(typed as in Tasks, or picked from the month), `!` makes it high priority, and `z` is Later; Upcoming has every task
with a date, the next 7 days one by one, then Later.
`/` or ⌘F searches every project (words in a title or note, or `#42`; `tasksnew search WORDS` from a terminal), and
`tasksnew new [LIST]` asks for a new task. `N` (or the + by Projects) makes a project; in the sidebar `r` renames it and
`d` deletes it with its tasks (Undo), as does its ⋯ menu or a right click. A project's tasks with a due go by date;
those without one follow in your own order: ⌥↑ ⌥↓ or a drag. `c` copies the note, and ⌘Z undoes the last changes one by one.
Its keys are Files' (`?` lists them): `j` `k` move, ⏎ opens a task and on its page does Do task, `p` Create plan, `x` done,
`m` writes to the session, `y` copies the number, `r` renames, `d` trashes (with Undo), `T` the session in a terminal.

## Signals

Tasks sends `task.added`, `task.done`, `task.snoozed` and `task.trashed` (with `by`: `user` or `claude`) and
`task.due` when a task's time comes, each with the task's `id`, `title`, `list` and `due`, for rules ([Signals](../../docs/signals.md)):
"when a task in the Home list comes due, turn on the hall light". `nightdrive signals watch 'task.*'` shows them.

## Where they are

- Each task is a VTODO file (iCalendar, the standard), a folder per list, in `~/.local/share/nightdrive/tasks`: the layout vdirsyncer keeps a CalDAV calendar in, so syncing them with iCloud or another server can come later without a conversion. [Hub](../../docs/hub.md) syncs them between your computers now, a task edited on two of them merged field by field. What another app wrote in a file (alarms, repeats, its own fields) is kept when Tasks changes it. A list's order is each task's `X-APPLE-SORT-ORDER`, which Nextcloud Tasks, tasks.org and Apple's CalDAV Reminders read too; a task moved on two computers before they synced keeps the newer move.
- A task moved to the trash stays in `~/.local/state/nightdrive/tasks/trash` for 30 days.
- `tasks disable` stops the notifications and takes Tasks out of the apps; your tasks stay.

Needs: nothing to set up (Python and notify-send, which Nightdrive has)

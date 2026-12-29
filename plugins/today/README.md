# Today

The day's review in one window, to get going in the morning: today's events, the tasks due or overdue, what needs you
in Tasks, your quick tasks, unread mail, Inbox and the Claude sessions waiting for you. It gathers what Calendar, Tasks, Mail, Inbox and
the bottom bar already have, so it opens at once and costs no tokens. On a quiet day Claude suggests what to do from
your open tasks, and on the day's first unlock a notification invites you to the review. It never opens by itself.

![Today: the day's events, the tasks due, Needs you, quick tasks, unread mail and Inbox](today.jpg)

## Using it

Open it from the launcher, or the morning notification's Open. Overview shows each part as a card of its first
five rows, two cards side by side where there is room; a card's heading, its Show all or the sidebar's rows (`1`–`9`)
show one part whole. A row opens in its own app: an event in Calendar, a task in Tasks, a
mail in Mail, a message in Inbox, a session in Tasks or its window, a quick task the very thing it came from (it stays
in Tasks' Quick tasks until cleared). Mail and Inbox bring their newest eight: the
row under them, *N more in Mail* (or *Inbox*), opens the app.

| Keys | |
| --- | --- |
| `?` | Today's keys |
| ↑ ↓ or `j` `k` | Pick a row; in Overview, on from a card's end to the card below. `gg` `Home` the first, ⇧G `End` the last |
| ← → or `h` `l` | In Overview: the card beside, at the same height (← from the left ones: the sidebar) |
| ⏎ `o` | Open it in its app (on Show all: the part whole; on *N more in Mail* or *Inbox*: the app); in one part's view `l` → too |
| Ctrl D | Mark the task done |
| `t` | Put the task on today (a suggestion's, or one due later) |
| `w` | Move the task off today: tomorrow, next Monday, in a week or no due |
| `r` | Claude suggests again (when Settings has suggestions on) |
| ⇧C | Ask Claude for a review of the day (in Ask Claude, with its tools) |
| `1`–`9` | The sidebar's rows: Overview, then each part |
| Ctrl ↑ ↓ | The view before, after |
| `h` ←, `Tab` | Keys to the sidebar: `j` `k` pick, `l` `o` ⏎ → or `Esc` back to the list |
| ⌘R | Read the day again (it does every 3 minutes, and as the window comes forward) |
| ⌘, | Settings |
| ⌘B | Hide or show the sidebar |

- Below 720 px the sidebar and the list take turns, and the cards go in one column when the list is narrower than 720 px.
- A part whose app isn't installed isn't there.
- **Where you were:** after a restart, an update or a crash Today opens on the same view, row and scroll. Closed by you it opens on the same view, from its top.

## The morning invitation

On the day's first unlock (`day.first_unlock`) a notification says "Good morning" and what the day has (3 events · 5
tasks · 12 unread), with Open. It is the signal `today.morning`, so a rule of yours can replace it
([docs/signals.md](../../docs/signals.md)): read it aloud, or open Today instead. Turn it off in Today's Settings, or
with `nightdrive rules mute default:today.morning`.

## On the phone

[Companion](../../docs/companion.md#today) has the same day as a view of its own, from its *Today* tile: the same parts in the same order, a task done or moved with a tap. It reads `today show --json`; Claude's suggestions are the ones kept for the day, never asked for from there.

## Claude's suggestions

When fewer tasks are due than Settings' *Quiet day* says (3), Claude picks up to five of your open tasks without a day, or due
later, and says why, once a day (the invitation asks, so they are ready when you open Today). A day whose tasks couldn't be read isn't quiet. `t` puts one on today.

- Claude gets the day's events and tasks and up to 80 open tasks in its prompt, and no tools: nothing it reads can make it act. Each part only as Settings › Claude › Access lets Claude read it; without Tasks there are no suggestions. No mail.
- Kept in `~/.cache/nightdrive/today` for the day; `r` or `today suggest --force` asks again.

## Commands

| Command | |
| --- | --- |
| `today` | The window |
| `today show [--json]` | The day's review; `--json` as the window reads it: `date`, `now`, `sources`, `events`, `tasks`, `needs`, `quick`, `mail`, `inbox`, `sessions`, `counts`, `summary`, `light`, `suggestions`, `settings`, and `errors` for a source that failed |
| `today suggest [--force] [--json]` | Claude's suggestions for a quiet day |
| `today invite` | The morning invitation, as the rule sends it |
| `today set suggest on\|off`, `today set few N` | Settings (`~/.config/nightdrive/today.json`); both at once: `today set suggest off few 5` |
| `today settings` | The window's Settings |
| `today install`, `today uninstall` | Today among the desktop's apps, or out of them |

Needs: Calendar, Tasks, Mail or Inbox for their parts; Claude Code for the suggestions

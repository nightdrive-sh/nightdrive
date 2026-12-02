# Nightdrive Hub: the client

Nightdrive's side of [Nightdrive Hub](https://github.com/nightdrive-sh/nightdrive-hub), a small server that carries
apps' files between one person's computers (Tasks, and Notes and Inbox where their plugins are on). Every computer keeps a full copy and reads it; the Hub tells
each what changed and keeps every version. Its rules are the Hub's `docs/protocol.md`.

```sh
nightdrive hub join https://hub.tailnet.ts.net   # remember the Hub, sync once, then on every change (below)
nightdrive hub sync                              # now; --json for the status, --allow-deletes (below)
nightdrive hub status [--json]                   # the last sync, and what waits to be sent (Settings › Hub shows it)
nightdrive hub timer on|off                      # the live service and the 5-minute timer
nightdrive hub live                              # the service itself (nightdrive-hub-live.service)
nightdrive hub leave                             # stop syncing; the files stay
```

## When it syncs

`nightdrive-hub-live.service` (`lib/live.py`) syncs within a second or two of a change on either side: an inotify
watch on each app's folder (a burst of writes is one look, and only files that differ from the manifest start a sync,
so a sync's own writes don't), and one waiting `changes?wait=50` request per collection to the Hub, which answers as
soon as another device writes. Its own writes coming back from the Hub start nothing. A Hub out of reach is tried
again after 2, 5, 15, 30 and then 60 s, and the first answer starts a sync. `nightdrive-hub-sync.timer` (5 minutes,
and on waking) stays as the fallback. The service and the timer go on and off together.

## What it does with your files

- Nothing is deleted because it is missing somewhere. Only a deletion made on another computer deletes here, and only
  a file not changed here since: a deleted task goes to Tasks' trash (30 days), anything else to
  `~/.local/state/nightdrive/hub/trash/`.
- An edit beats a deletion, on either side: the edited file comes back.
- The same task edited on two computers is merged field by field from the version both last agreed on (Tasks'
  `lib/merge.py`): a field changed on one side takes that side's; changed on both, the newer `LAST-MODIFIED` wins and
  the other value goes at the end of the task's notes; a field cleared on one side and changed on the other keeps the
  change. The client keeps that agreed version itself (`~/.local/state/nightdrive/hub/base/`), as the Hub serves only
  the newest.
- With no agreed version (a first sync) both are kept: the Hub's stays in place and this computer's becomes a task of
  its own, its title followed by the computer's name.
- Notes (`lib/notes_rule.py`, its rules in `plugins/notes/lib/hub_rules.py`): `.md` and pictures under `~/Notes`.
  A note edited on both sides is kept twice, this computer's as `Title (host).md` with the heading to match. A rename
  is a new file and a deletion on the Hub: the sync asks the rule which file new on one side (made here since the last
  sync, or new in this pull) holds the old name's agreed content (the same bytes, or the same text under another
  heading), and puts the other side's edit there instead of bringing the old name back (`Rule.moved`, `carry`,
  `moved_away`). A deleted note goes to the freedesktop trash (Files'), a renamed one without a copy there.
- Inbox (`lib/inbox_rule.py`, its merge in `config/inbox/hub_merge.py`): a folder per message, `message.json` and its
  files; not `history/` (an update's undo, the updating computer's own). `message.json` edited on two computers is
  merged field by field: read and archived win at their first time, the newer `updated` brings the sender's fields
  whole and makes it unread again. A message deleted elsewhere goes with its folder. Archiving is a field, not a move
  (the store's `migrate()` turns an old `archive/` folder into that before the first scan), so it sends no file again.
- A new Hub (another server id), a Hub restored from a copy, or one put back by hand (its newest version older than
  one this computer has seen): a fresh start. Files with the same content match, nothing is deleted on either side, and
  the manifest from before tells which side of a difference is newer (`lib/fresh.py`: it keeps a few earlier contents
  of each file), so an older copy on the Hub doesn't roll an edit back and a newer one is taken. Only two that both
  changed are merged or kept both.
- Many files gone at once (over 20 and over half) are held back: `sync --allow-deletes` sends them. A folder gone
  altogether (a disk not mounted) stops its sync until it is back.
- A Hub out of reach isn't an error: the changes wait and go with the next sync.

## The files

| File | What |
| --- | --- |
| `lib/cli.py` | the command, status, timer |
| `lib/sync.py` | one sync of one collection: first from the Hub, then to it |
| `lib/live.py` | the service that starts a sync on a change here or on the Hub |
| `lib/manifest.py` | what this computer and the Hub last agreed on (`~/.local/state/nightdrive/hub/<collection>.json`) |
| `lib/fresh.py` | a fresh start's choice: which side of a difference is newer |
| `lib/bases.py` | the content of that agreement, kept for a merge (`…/hub/base/<collection>/`) |
| `lib/client.py` | the Hub's requests |
| `lib/apps.py`, `lib/tasks_rule.py`, `lib/notes_rule.py`, `lib/inbox_rule.py` | each app's folder and its answer to a conflict, a rename or a deletion |
| `lib/settings.py` | `~/.config/nightdrive/hub.json` (the Hub joined), the state folder, the lock |
| `lib/testhub.py`, `lib/devices.py` | for the tests: a Hub in memory, devices with homes of their own |
| `lib/newhub_test.py` | a Hub replaced or restored, against the Hub in memory and the real one |
| `lib/tree_watch.py` | `hub live`'s inotify watch on folders at any depth (Notes, Inbox) |
| `lib/notes_sync_test.py` | Notes between two devices: renames, copies, the trash (e2e_test runs it on the real Hub) |
| `lib/inbox_sync_test.py` | Inbox between two devices: read and archived merged, an update, an undone message, the old archive (e2e_test too) |

`e2e_test.py` runs the sync scenarios against the real Hub when its checkout is in `~/Projects/nightdrive-hub` (or
`NIGHTDRIVE_HUB_SRC`), as `merge_sync_test.py` does its merges; the other tests need nothing.

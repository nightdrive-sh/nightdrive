# Nightdrive Hub: the client

Nightdrive's side of [Nightdrive Hub](https://github.com/nightdrive-sh/nightdrive-hub), a small server that carries
apps' files between one person's computers (Tasks and Snippets, and Notes, Inbox, Recorder, Deck, Podcasts, Reader and Mail's notes where their plugins are on). Every computer keeps a full copy and reads it; the Hub tells
each what changed and keeps every version. Its rules are the Hub's `docs/protocol.md`.

```sh
nightdrive hub setup here                        # the Hub on this computer: Tailscale checked, installed, joined
nightdrive hub setup USER@HOST                   # the Hub on another Linux machine over ssh, then joined
nightdrive hub join [https://hub.tailnet.ts.net] # remember the Hub, sync once, then on every change (below);
                                                 # without the address, one of your own Hubs found in the tailnet;
                                                 # [--yes]: a changed Hub at the address without asking
nightdrive hub find [--json]                     # the Hubs in the tailnet and their owners (every machine asked
                                                 # on port 8470)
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
again after 2, 5, 15, 30 and then 60 s, and the first answer starts a sync. A sync that didn't reach the Hub is tried
again by itself, at most 10 s apart for the first half a minute and then up to 60 s, so a change made in a short network
cut goes within some 10 s of its end. An error in one app's folder or an answer
that isn't the Hub's is logged, and the service goes on. `nightdrive-hub-sync.timer` (5 minutes,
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
- Recorder (`lib/recorder_rule.py`): `NAME.wav` and `NAME.txt` in its folder, no deeper; not `.wav.part` (a WAV being
  joined) or exports. Two different recordings of one name: the Hub's keeps it, this one and its own transcript become
  `NAME (host)` (`Rule.keep_file`; a transcript that came first waits under that name). A deleted one goes to the
  freedesktop trash.
- A name in macOS's spelling (Unicode NFD: "ä" as two characters), which the Hub refuses, is made NFC before the send
  (`lib/nfc.py`), in every collection; a taken name gets ` 2`, a recording's files one new name together. The rule then
  writes the new name where the old one was (`Rule.relink`: a task's texts, a note's picture links, `message.json` and
  its history). The apps' own copies (an attachment, a picture put in a note) are NFC from the start.
- Deck (`lib/deck_rule.py`): its seven data files in `~/.local/share/deck`, by name; not its keys, settings or
  per-computer state, which live elsewhere. Deck is a player of its own that knows nothing of the Hub, so it merges its
  own files: the rule runs `deck merge NAME BASE MINE THEIRS` (none, a failure or 10 s: both kept). Its rule merges
  without an agreed version too (`Rule.merges_without_base`, an empty BASE), so two shelves from before joining become
  one. It syncs only once Deck has made the folder (`wanted`): a Hub-made folder would look already moved to a newer
  Deck, which would leave the older data behind.
- Studio (`lib/studio_rule.py`, #5328): `<host>/NAME.m4a` and `NAME.json` in `~/.local/share/nightdrive/studio-hub`,
  the songs Studio exports for listening (`plugins/studio/app/songsync.py`), which Companion's Studio view plays. Each
  computer writes only its own folder, so the default answers do; a song's two files are one item, and an emptied
  folder (Studio's switch off) isn't held. Synced where Studio is on or the folder is there.
- Snippets (`lib/snippets_rule.py`, its merge in `config/hypr/scripts/snippets_merge.py`): `snippets.json` alone
  in `~/.config/nightdrive`, among the desktop's own settings, so the scan doesn't go into its folders (`Rule.flat`) and
  the live watch is on that folder only. Merged by trigger from the agreed version, and without one too
  (`merges_without_base`): what either side added, changed or removed; a trigger changed on both keeps the Hub's text
  and this computer's as `TRIGGER (host)`. Written mode 600 (`Rule.private`: the file, its agreed copy, a conflict's
  copy), under the `snippets` command's own lock (`snippets.json.lock`). A file the command can't read (or one trigger
  twice) is neither sent nor taken from the Hub (`Rule.refuses`), said as skipped in the status. The Hub's Ask copy
  syncs only the apps `NIGHTDRIVE_HUB_APPS` names (`apps.rules`), not Snippets. The daemon reads it again when its time
  changes and the launcher at each opening, so a sync's change needs no restart.
- Mail's notes (`lib/mail_notes_rule.py`): `~/.local/share/nightdrive/mail-notes`, a file per note, read and written by
  Mail's own `plugins/mail/lib/notestore.py`, under its lock and mode 600. A note whose text only one side changed takes
  that text; two different texts stay as two notes, this computer's under an id made from the note and its text, so a
  sync made again adds no third. A file that isn't a note is neither sent nor taken (`Rule.refuses`).
- Maps' favourites (`lib/maps_rule.py`): `~/.local/share/nightdrive/maps`, a file per place, read and written by Maps' own
  `plugins/maps/lib/favstore.py`, under its lock and mode 600. A file's name comes from the place (its id in OpenStreetMap,
  else its point), so one saved on two computers meets in one file, merged field by field (`favstore.merge`), also without
  an agreed version. The user's own order is `order.json` beside them (`favorder.py`), Locations in it by a hash of their name:
  the later one, with what only the other has in it. A saved route is
  `route-KEY.json` (`routestore.py`), its name and the route itself merged apart. A file that is none of them is neither sent nor taken (`Rule.refuses`).
- Podcasts (`lib/podcasts_rule.py`, its merge in `plugins/podcasts/lib/merge.py`): `~/.local/share/nightdrive/podcasts`,
  under the `podcasts` command's lock and mode 600. A place, a mark as heard and what plays go by the latest change (`at`), Up
  Next keeps what either side added and the later side's order, also without an agreed version. The feeds are fetched by
  the Hub's own service (`hub/podcasts` in its repo; its `docs/podcasts.md` has the files and the rule), a client of the
  same collection. A sync that brought a feed runs `podcasts announce`, which sends `podcast.episode`
  (`Rule.after_sync`). It has a lock of its own (`Rule.own_lock`), so `hub sync --only podcasts` waits for no upload.
- Reader (`lib/reader_rule.py`, its merge in `plugins/reader/lib/merge.py`): `~/.local/share/nightdrive/reader`, mode 600, a
  folder only the sync writes. Reader keeps its `feeds.json` and `state.json`, and `plugins/reader/lib/synced.py` exchanges what
  differs with the folder, before the pull (`Rule.begin`), after it and at the end, under Reader's lock; `Rule.waiting` tells
  `hub live` of a change not yet there. Each feed and mark has the time of its last change (`at`), one taken away too, for
  60 days (a read mark) or a year (Saved, Read later), so files merge without an agreed version. A story in Saved or Read later
  goes along (`stories/`, its text in `texts/`), deleted once it is in neither. `gone` (the stories a computer dropped) stays
  its own, as another may keep its stories for another time. The server needs nothing for it.
- Settings (`lib/settings_rule.py`): `nightdrive sync`'s git bundles, `<machine>.bundle` in
  `~/.local/state/nightdrive/sync/bundles`, once the machine joined it (#3359). Each machine writes only its own, so the
  default rule's caution is all it needs; the merge is in the settings' own repository (`config/hypr/scripts/ndsync.py`).
- A file over 16 MiB (`NIGHTDRIVE_HUB_BIG`) is a big file (`lib/sync_big.py`, `lib/transfer.py`): sent in pieces of up
  to 8 MiB (protocol.md › Big files), the Hub finding an unfinished upload again by its path and hash, so a sync after
  a break sends only the rest and the client keeps no upload state; fetched as it comes into
  `~/.local/state/nightdrive/hub/partial/<collection>/<hash>` and gone on with by `Range` next time (dropped after a
  week), its hash checked before it is moved in place. Never merged: when the Hub has another file of the name, this
  one is kept beside it (`keep_file`). A Hub without uploads in its Info gets a file up to 64 MiB as one write, and a
  bigger one is refused (`too_large`) until it is updated. Its hash is kept by size, times and inode
  (`…/hub/hashes/<collection>.json`), so a scan doesn't read every recording again.
- Another server id at the joined address stops the sync (status `hub_changed`, the bar's `hub` module, Settings ›
  Hub) until `hub join` again, which names the machine's owner and asks (#4348): a reused MagicDNS name would
  otherwise get everything. `join` without an address offers only this person's own machines (Tailscale's `UserID`
  as `Self`'s, not tagged) and lists every machine answering, two with the same id included (`lib/find.py`).
- A new Hub (another server id, once joined again), a Hub restored from a copy, or one put back by hand (its newest version older than
  one this computer has seen): a fresh start. Files with the same content match, nothing is deleted on either side, and
  the manifest from before tells which side of a difference is newer (`lib/fresh.py`: it keeps a few earlier contents
  of each file), so an older copy on the Hub doesn't roll an edit back and a newer one is taken. Only two that both
  changed are merged or kept both.
- Many files gone at once (over 20 and over half) are held back: `sync --allow-deletes` sends them. A folder gone
  altogether, or with none of its files where it had more than one (a disk not mounted, its mount point an empty
  folder), stops its sync until it is back (`missing`, `emptied`); `--allow-deletes` sends an emptied one's deletions.
  Tasks and Inbox empty their own folders (`Rule.holds_emptied` False): only a mount point that changed holds theirs.
  The manifest keeps the folder's real path and the mount point under it (`place`, `lib/root_check.py`): another
  folder (Recorder's changed in its settings) or another disk with files is a fresh start (`moved`), which deletes
  nothing and fills the new folder from the Hub.
- One file's trouble (`lib/trouble.py`: no permission, a name that isn't UTF-8 or doesn't fit, a folder in its place, a
  link out, a merge that fails) skips that file: its path and reason are in the report's `skipped`. What the scan can't
  read (`manifest.Files`: `blocked`, and links in `aside`) is never taken for deleted, nor anything under it. A change
  from the Hub that couldn't be taken in waits in the manifest's `held` and is tried again on every sync, as the cursor
  goes past it; until then the path isn't sent either.
- What ends one collection's sync (an error of the Hub's, a full disk) is its report's `error` and the state `error`; the
  other collections go on. Only a Hub out of reach or another Hub ends them all.
- A Hub out of reach isn't an error: the changes wait and go with the next sync.

## The files

| File | What |
| --- | --- |
| `lib/cli.py` | the command, status, timer |
| `lib/find.py` | finding the Hub in the tailnet for `join` without an address and `find` (`find_test.py`) |
| `lib/setup.py` | `hub setup`: Tailscale's checks, the Hub's code fetched and `install-server.sh` run, joining (`setup_test.py`: a fake tailscale and installer) |
| `lib/remote.py` | `hub setup USER@HOST`: the same on another machine over one shared ssh connection, its checks before a yes, sudo steps with `ssh -t` (`remote_test.py`, `sshlogin_test.py`: a fake ssh into a second throwaway home, `remotecase.py`) |
| `lib/sync.py` | one sync of one collection: first from the Hub, then to it |
| `lib/trouble.py` | an error: one file's or everyone's, and its words (`trouble_test.py`, and between two devices `trouble_sync_test.py`) |
| `lib/live.py` | the service that starts a sync on a change here or on the Hub |
| `lib/manifest.py` | what this computer and the Hub last agreed on (`~/.local/state/nightdrive/hub/<collection>.json`) |
| `lib/fresh.py` | a fresh start's choice: which side of a difference is newer |
| `lib/root_check.py` | a collection's folder gone, emptied or another one: held, or a fresh start (`root_check_test.py`) |
| `lib/bases.py` | the content of that agreement, kept for a merge (`…/hub/base/<collection>/`) |
| `lib/client.py` | the Hub's requests |
| `lib/sync_big.py`, `lib/transfer.py` | big files: in pieces, read as they come, going on after a break (`transfer_test.py`: a commit's refusals) |
| `lib/apps.py`, `lib/tasks_rule.py`, `lib/notes_rule.py`, `lib/inbox_rule.py`, `lib/recorder_rule.py`, `lib/deck_rule.py`, `lib/settings_rule.py` | each app's folder and its answer to a conflict, a rename or a deletion |
| `lib/chat_rule.py` | Chat's shared files (`~/.local/share/nightdrive/chat-hub`: the Hub's soju, muted channels, push keys), once Chat made the folder (`chat_sync_test.py`); Chat's own side on the Hub's machine is `plugins/chat/hub` (`hub setup … chat on`) |
| `lib/remind_rule.py` | reminders for the phone while the computer is off (Reminders on the phone, below) |
| `lib/studio_rule.py` | Studio's songs for listening, a folder per computer (`studio_sync_test.py`) |
| `lib/podcasts_sync_test.py`, `lib/podcasts_e2e_test.py` | Podcasts between two devices with made-up feeds: the Hub in memory, and the real one with its fetching service |
| `lib/reader_sync_test.py`, `lib/reader_lost_sync_test.py`, `lib/reader_e2e_test.py` | Reader between two devices (`lib/readercase.py`): changes on both, files lost or edited by hand, and the real Hub |
| `lib/maps_sync_test.py` | Maps' favourites between two devices: one place saved, changed and removed on either (e2e_test too) |
| `lib/mail_notes_sync_test.py` | Mail's notes between two devices: an edit, a deletion, one note edited on both (e2e_test too) |
| `lib/settings.py` | `~/.config/nightdrive/hub.json` (the Hub joined), the state folder, the lock, and a collection's own (`Rule.own_lock`) |
| `lib/testhub.py`, `lib/devices.py` | for the tests: a Hub in memory, devices with homes of their own |
| `lib/newhub_test.py` | a Hub replaced or restored, against the Hub in memory and the real one |
| `lib/tree_watch.py` | `hub live`'s inotify watch on folders at any depth (Notes, Inbox, Recorder, Deck) |
| `lib/notes_sync_test.py` | Notes between two devices: renames, copies, the trash (e2e_test runs it on the real Hub) |
| `lib/inbox_sync_test.py` | Inbox between two devices: read and archived merged, an update, an undone message, the old archive (e2e_test too) |
| `lib/deck_rule_test.py`, `lib/deck_sync_test.py` | Deck's rule with a fake `deck merge`, and between two devices: a shelf merged, also on a first sync, or kept aside without `deck merge` |
| `lib/recorder_sync_test.py` | Recorder between two devices: a cut upload and download going on, a conflict's copy, the trash (e2e_test runs those that don't break a connection) |

## Reminders on the phone

`rules/` is `nightdrive-hub-rules` (docs/hub.md › Reminders on the Hub, #5733): a client of the Hub on its machine that
tells a computer's reminder on the phone when the computer hasn't. `server.py` follows the collection `remind`, `due.py`
says which are due, `rules_setup.py` is `hub setup … rules on|off|update` and `nightdrive update`'s step. It runs from
the files (`FILES` there) copied to that machine. The computer's side: `config/signals/remind_hub.py` (what each file in
the collection is), `lib/remind_rule.py`, `config/hypr/scripts/remind_answers.py`; the sending is Companion's
(`config/companion/lib/phones.py`), shared with Chat's notifier. Tests: `rules_test.py`, `computer_test.py` (real computers
against the Hub in memory), `rules_setup_test.py` (a fake machine).

### Rules

Rules marked for the Hub (docs/hub.md › Rules on the Hub, #5735) are files of the same collection. The Hub itself
knows nothing of them.

| File | What |
| --- | --- |
| `rules/shelf.py`, `rules/runner.py` | What both services share: the collection as a client sees it, and running rules (once, never late, failures told) |
| `rules/crossings.py` | The phone's coming to a location and leaving it, for reminders and rules: which one each hasn't had yet |
| `rules/server.py` | `nightdrive-hub-rules`: reminders, and rules of a time or a location and a notification |
| `rules/home.py`, `rules/ha.py` | `nightdrive-hub-home`: rules with Home Assistant, a system service that alone has the token, and its connection |
| `rules/rules_ha_setup.py`, `rules/rules_ha_token.py` | `hub setup … rules ha on|off|update`, and why a pasted token was refused |
| `config/signals/rules_hub_check.py` | What such a rule may be. Checked on the computer as it is made and on the Hub before each run |
| `config/signals/rules_hub.py` | The computer's side: the mark, the files, what the Hub said back |

Tests: `crossings_test.py`, `runner_test.py`, `runner_doubt_test.py`, `runner_again_test.py` (nothing late or twice), `home_computer_test.py`, `home_test.py`, `home_away_test.py` (a made-up Home Assistant, `fakehome.py`), `rules_ha_setup_test.py`.

## Ask Claude on the Hub's machine

`ask/` is `nightdrive-hub-ask` (docs/hub.md › Ask Claude on the Hub, #4421). `server.py` handles Companion's `/api/ask`
requests on a Unix socket behind `tailscale serve --https=8471` and lets in only tailscaled and the owner's login, one
request a connection (a body left unread must not become the next request). `turn.py` runs one `claude -p` with the
desktop's flags, the Hub's MCP server (`config/mcp/hub.py`) and the desktop's `events.jsonl` form. `install.py` is `hub
setup … ask on|off`; it gives the unit the Hub's address and id as this computer has them, and `joined.py` joins the
service's copy again when its own differ (never on a restart alone, #4679). `copysync.py` syncs the copy, the first time
in a thread beside the server; `claudebin.py` picks the newest Claude Code in `~/.local/share/claude/versions` (a folder,
as SELinux stops systemd from binding a file into the sandbox's empty home, #6180); `started.py` says why the service
didn't start. Tests: `server_test.py` (a fake Claude), `claudebin_test.py`,
`install_test.py` (a fake machine), `joined_test.py` (a Hub set up again or moved), `e2e_test.py` (the real server and
MCP tools against the Hub in memory).

`e2e_test.py` runs the sync scenarios against the real Hub when its checkout is in `~/Projects/nightdrive-hub` (or
`NIGHTDRIVE_HUB_SRC`), as `merge_sync_test.py` does its merges; the other tests need nothing.

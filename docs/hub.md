# Hub

Nightdrive Hub keeps your apps' data the same on all your computers, through a small server of your own instead of a
paid cloud. Every computer keeps a full copy and works on it, online or not: the Hub only carries the changes between
them and keeps every version.

- **What syncs:** Tasks (with their attachments) and the launcher's Snippets, and Notes (with their pictures), Inbox,
  Recorder, Deck, Podcasts, Reader's feeds and marks, Studio's songs, your notes in Mail and Maps' favourites where their plugins are on.
- **Settings:** the Hub carries them too, for [`nightdrive sync`](sync.md).
- **Companion:** with [Companion](companion.md) on, a computer also leaves its Claude Code sessions there as they were
  when it last looked (`companion/<computer>/sessions.json`), for the iOS app to show while the computer is off.

![The Hub in the middle: a laptop, a desktop, a phone and a tablet send their changes to it, and it passes each one on to the others](screenshots/hub.svg)

## Setting up a Hub

The Hub is a server on one of your machines, reached over Tailscale. Set it up once, from any Nightdrive computer:

```sh
nightdrive hub setup             # or Settings › Hub › Set up a Hub…
```

It asks where the Hub goes: this computer, another Linux machine (a home server, a VM) over ssh, or one that runs a Hub
already. Each way checks first, names every fix in a line before anything changes, and ends with this computer joined.

Running it again changes nothing once it is done: it keeps the Hub's data folder and owner, and stops rather than move
a Hub served on another port (say that one with `--port`). The choices as commands:

```sh
nightdrive hub setup here        # this computer; --port N (default 8470), --owner LOGIN on a tagged machine
nightdrive hub setup you@server  # another machine over ssh (ssh:NAME for a Host in ~/.ssh/config); --port, --owner
nightdrive hub setup URL         # join a Hub that runs already
```

**Here** checks Tailscale (installed, logged in, MagicDNS and HTTPS certificates on), fetches [the Hub's
code](https://github.com/nightdrive-sh/nightdrive-hub) at the commit this Nightdrive release pins, says which
(`Nightdrive Hub v… (commit)`; `HUB_FROM=DIR` for a checkout of your own) and runs its `install-server.sh`. Two steps need sudo once, and it prints them for your terminal: `tailscale serve` and `loginctl
enable-linger`; run them and `setup here` again.

**Over ssh**, that machine needs Linux with systemd, Python 3.9 or newer with sqlite3, tar, Tailscale logged in to your
tailnet, and a user of yours who may use sudo (not root). It logs in first: answer the password, or approve the key in
1Password, within two minutes. Nothing changes there until you answer yes to what setup
lists, which names the Hub's code; then it copies that code's tracked files there, runs `install-server.sh` and the two sudo steps there (sudo asks for that
machine's password). On a tagged machine the Hub's owner is your Tailscale login here.

**By hand** (a machine without ssh, or to see each step): on the machine that will be the Hub, clone the Hub's code and
run its `install-server.sh` (`--help` for its options), then `nightdrive hub join` here.

### Updating the Hub

Setup leaves a Hub that runs as it is, its code too, even when a newer Nightdrive pins newer code; it prints the
commit it pins. To update, run `install-server.sh` again on the Hub's machine from that commit. It keeps the Hub's data
folder, nightly copy, owner and port, and restarts the Hub; the devices go on as before.

```sh
git clone https://github.com/nightdrive-sh/nightdrive-hub ~/nightdrive-hub-code    # once; later git fetch there
cd ~/nightdrive-hub-code && git checkout --detach COMMIT && ./install-server.sh
```

## Joining a Hub

On each other computer (or Settings › Hub › Join a Hub…):

```sh
nightdrive hub join
```

Without an address it looks for the Hub in your tailnet (every machine on port 8470) and asks to join the one it finds
(No unless you say yes), or which one when there are more. `nightdrive hub find [--json]` only lists them, with each
machine's Tailscale owner.

- Only your own machines are offered. A Hub on someone else's (shared into your tailnet, or a tagged machine) is listed
  with its owner and joined only by its address, if you trust it: the Hub gets every app's files.
- A Hub on another port is joined by its address too: `nightdrive hub join https://<machine>.<tailnet>.ts.net:PORT`.

That syncs once and then on every change: a task added or done on one computer (or on the Hub, from the phone) is on
the others within seconds. A quiet Hub costs one request a minute, and a sync every few minutes catches what that
missed (the computer asleep, the Hub away).

**Settings › Hub** (in the [Settings window](settings.md): Backup & Hub › Hub) shows the Hub, when the last sync went through, what each app's last sync did, and *Sync now*. In a
terminal:

```sh
nightdrive hub sync              # now (--json for the result)
nightdrive hub status [--json]   # the last sync, what waits to be sent, and what was skipped
nightdrive hub timer on|off      # the sync on every change and every few minutes
nightdrive hub leave             # stop syncing; every file stays on this computer
```

A Hub out of reach (a laptop away from home) isn't an error: the changes wait on the computer and go as soon as it is
in reach again.

A file that can't be synced (no permission to read it, a name that isn't UTF-8, a folder where the Hub has a file) is
skipped, and the rest goes on: `nightdrive hub status` and Settings › Hub name it with the reason. It isn't deleted
anywhere, and it syncs by itself once what was in the way is gone. A link in an app's folder isn't synced, nor what is
behind it.

A file named on a Mac may spell "ä" in a way the Hub doesn't take. The sync gives it the usual spelling, and what names
it (a task's note, a note's picture) follows; when a file of that name is there already, both stay, this one as *Name 2*.

## The same task edited on two computers

When both computers changed a task before they synced, the two are merged field by field: a new title on one and a
new due date on the other both stay. When both changed the same field (the title on both), the newer change wins, and
the other value is written at the end of the task's notes (*Edited on two computers. Not kept from the older edit …*),
so nothing is lost. A field cleared on one computer and changed on the other keeps the change.

When there is no earlier version both agreed on (the first sync of a computer that already had tasks), both are kept
instead: the Hub's in the task's place, and this computer's as a task of its own beside it, its title followed by the
computer's name, and a number of its own. Delete the one you don't want.

Nightdrive's iOS app merges its own copy of Tasks by the same rule (the Hub's `tests/cases` hold both to it): there the device's name stands for the computer's, and its copy waits for a computer to number it.

## Notes

Notes syncs `~/Notes`: the notes (`.md`) and their pictures, in folders of any depth. Other files there, hidden ones
and empty folders stay on their computer.

- A note edited on two computers before they synced is kept twice: the other computer's in its place, and this one's
  beside it as *Title (laptop)*, the computer's name in its title and file name. Keep what you want of the two.
- A note renamed (its file follows its title) or moved to another folder on one computer, and edited on another
  meanwhile, keeps the edit under its new name; the old name doesn't come back. Only when it was edited on both sides
  too are both kept.
- A note deleted on another computer goes to the trash here, where Files restores it.
- Two notes whose names differ only by case (`Plan.md`, `plan.md`) are one file on the phone, so Notes doesn't make
  such names: the second is *Plan 2*.

Nightdrive's iOS app keeps its own copy of the notes by the same rules ([Companion](companion.md)): a note edited there
and on a computer before they synced is kept as *Title (iPhone)* (or *iPad*), and a note deleted there goes to the
computers' trash.

## Inbox

Inbox syncs its messages (`~/.local/share/nightdrive/inbox`), each with its files: every computer's on every computer,
each saying which one it was left on.

- Read on one computer is read on all, and archived on one is archived on all. When two computers marked one
  message before they synced, both marks stay; a message its sender updated meanwhile is unread again, as an update
  makes it here.
- A message's buttons that act on the computer it was left on (open, run, session, Try, Land) work only there.
- A message taken back by its sender (`inbox_post`'s undo) goes from every computer, with its files, even when another
  computer marked or updated it before they synced. Its undo of an update stays on the computer that made
  the update.
- The first sync sends the whole inbox, archive too, pictures and all.

Nightdrive's iOS app keeps its own copy of the inbox by the same rules ([Companion](companion.md)): read and archived
there reach the computers when it syncs, and a message's buttons that act on a computer work while it is on.

## Recorder

Recorder syncs its recordings (`~/Recordings`, or the folder its settings name): each one's WAV and its transcript.
A recording being made, and its exports (MP3 and the rest), stay on their computer. When its folder is changed, the
new one fills from the Hub, and nothing is deleted ([Deletions](#deletions)).

- A recording goes in pieces, and one that was cut off (a laptop's lid closed, the network gone) goes on from where it
  was at the next sync, sending and fetching alike. A big one takes a while the first time; the Hub's other apps wait
  behind it on that sync.
- A transcript made later, on any computer, follows its recording.
- A recording made on the phone with [Companion](companion.md) goes to the Hub as AAC (its own collection,
  `recorder-in`), and the first computer with Recorder to claim it there takes it in, the others leaving it to that
  one: a WAV here and everywhere, transcribed once, and gone from the Hub's `recorder-in`. The phone gets the transcripts only, never the WAVs.
- Two different recordings of one name (made on two computers at the same minute): the other computer's keeps the
  name, and this one's becomes *Name (laptop)*, its transcript with it.
- A recording deleted on another computer goes to the trash here, where Files restores it. A renamed one is a new
  recording on the Hub and a deletion of the old name.
- A Hub from before pieces (its `docs/protocol.md` › Big files) takes recordings up to 64 MiB (about eleven minutes) whole
  and keeps a longer one back until it is updated: `nightdrive hub status` shows it as skipped (`too_large`).

## Deck

Deck syncs its data (`~/.local/share/deck`): the shelf, Curated and its history, your favourite and own genres, and
what you have played and listened to. Its API keys (`~/.config/deck/keys.toml`), its settings (`config.toml`) and
what it is playing now stay on each computer.

- Deck merges its own files when two computers changed one before they synced: albums and genres added or removed on
  either side are added or removed on both, Curated keeps the newer week's list with the albums rejected on either
  side left out, and the histories are put together. Two shelves kept before joining become one.
- It syncs once Deck has moved its files there, which it does when it starts (an older Deck kept them in
  `~/.config/deck` and `~/.local/state/deck`): update Deck on each computer. Where Deck can't merge a file, this
  computer's side waits in the Hub's conflicts folder.
- Deck works the same without a Hub: it only reads and writes its files, and an open Deck shows what a sync brought.

## Studio

Studio puts each song there as AAC (`~/.local/share/nightdrive/studio-hub/<computer>/`), about a minute after it was
last changed, for [Companion](companion.md)'s Studio card to play ([Studio](../plugins/studio/README.md)). The songs
themselves (`.studio`) stay on their computer.

- Each computer has a folder of its own there and changes only that one, so two computers' songs of one name are both
  kept. A computer without Studio gets the songs once that folder is there.
- Sync songs to Hub in Studio's songs (⌘O), on by default once a Hub is set up: turned off, this computer's songs go
  from the Hub.

## Snippets

The launcher's snippets (`~/.config/nightdrive/snippets.json`, Launcher › Tools › Snippets) are the same on every
computer: one added, changed or removed on one is there on the others a moment later, and expands there as soon as it
arrives where auto-expand is on.

- Merged snippet by snippet, by trigger: changes on two computers both stay. A trigger given two different texts keeps
  both: the Hub's under the trigger, the other as `TRIGGER (computer)`; remove the one you don't want.
- The first sync keeps the snippets every computer had before joining.
- A `snippets.json` edited by hand that doesn't read, or gives one trigger twice, stays on that computer until it is
  fixed: `nightdrive hub status` says why.
- Auto-expand (`nightdrive snippets enable`) stays each computer's own choice. The file stays readable by you alone.
  The Hub's Ask Claude doesn't get your snippets.

## Mail's notes

Your own notes on messages in [Mail](../plugins/mail/README.md) (`~/.local/share/nightdrive/mail-notes`) are the same on
every computer with Mail: one written, edited or deleted on one shows so on the others. Only the notes sync, not the
mail: a note shows where its message is.

- One note edited on two computers before they synced keeps both texts: the Hub's in its place, and the other as a note
  beside it under the same message. Delete the one you don't want.
- A note deleted on another computer goes to `~/.local/state/nightdrive/hub/trash/mail-notes` here.
- The files stay readable by you alone, and the Hub's Ask Claude doesn't get them.

## Maps' favourites

The places you saved in [Maps](../plugins/maps/README.md) (`~/.local/share/nightdrive/maps`) are the same on every
computer with Maps.

- The same place saved or changed on two computers before they synced stays one: each side's changes are kept, the later
  name and icon win, and two notes are put one under the other.
- Your own order of them comes along. Moved on two computers before they synced, the later order stays.
- One removed on another computer goes to `~/.local/state/nightdrive/hub/trash/maps` here.
- The files stay readable by you alone, and the Hub's Ask Claude doesn't get them.
- Your [saved routes](../plugins/maps/README.md#saved-routes) come along too. One renamed on one computer and changed on another gets both; changed
  on two, the later one stays.
- Your Locations among them come with [`nightdrive sync`](sync.md), not from here.

## Podcasts

[Podcasts](../plugins/podcasts/README.md) is the same on every device: subscriptions, episodes, Up Next, how far you are in
each episode and what you have heard (`~/.local/share/nightdrive/podcasts`).

- The Hub fetches the feeds itself, about once an hour and within seconds of a new subscription, so new episodes come
  with every computer off. It downloads no episodes: your devices get those from the podcast's own server.
- Its machine needs the internet for that. The service (`nightdrive-hub-podcasts`) comes with the Hub; a Hub from before
  it needs [updating](#updating-the-hub), and until then each computer fetches for itself.
- The latest change wins: an episode goes on from where you last listened, on whichever device, also when that is earlier
  in it. Up Next changed on two devices keeps what was added on either.
- Only unsubscribing deletes a podcast on the other devices. Files lost here, or the whole folder, come back from the Hub.
- Its log: `journalctl --user -u nightdrive-hub-podcasts` on that machine. A feed that fails says so in `podcasts list`.

## Reader

[Reader](../plugins/reader/README.md) has the same feeds, with their names and order, on every computer, and the same
stories read, in Saved and in Read later. Your computers fetch the stories themselves, each on its own.

- **Changed on two computers** before they synced: each story's mark and each feed goes by its latest change. A story made
  unread stays so, and a feed removed stays removed.
- **Saved and Read later** bring the story with its text, also when its feed no longer has it. Its pictures are fetched from
  their site.
- **Not synced:** the other stories' texts, your books, where you were in the window, and the settings.
- **A feed on your local network** (a NAS's) is on every computer, and gives an error on one that can't reach it.
- **A lost `feeds.json`** comes back at the next sync. To remove a feed, take its line out or remove it in Reader.

## Task numbers

A task added on the Hub without a number (from Companion) gets the next free number on the first computer that syncs
it, and every other computer gets the same one. Two computers that gave the same number to two tasks before they
synced keep it for the older task; the newer gets the next free one, and its notes say *Renumbered: #N …*. When two
computers number one task at once, the number that reached the Hub first stays.

## Deletions

- A task deleted on another computer goes to Tasks' trash here (30 days), its attachments with it.
- An edit beats a deletion: a task edited on one computer and deleted on the other comes back.
- Nothing is deleted because it is missing somewhere. Many tasks gone at once (over 20, and over half) are held back:
  `nightdrive hub sync --allow-deletes` sends them.
- An app's folder gone altogether, or empty where it had more than one file (a disk not mounted, its mount point
  left as an empty folder), stops that app's sync until it is back: nothing is fetched into it and nothing deleted.
  For Tasks and Inbox, which keep their folders themselves, only a folder gone or a disk missing under it stops it.
- `nightdrive hub status` says so. If you emptied the folder on purpose, `nightdrive hub sync --allow-deletes` deletes
  the files on the Hub and the other computers too.
- Another folder for an app (Recorder's changed in its settings) is synced afresh: the new folder gets everything from
  the Hub, and nothing is deleted anywhere. The old folder keeps its files.

## When the Hub is lost

Every computer has all the files, so losing the Hub loses no tasks, notes or recordings. Set up a new one
(`install-server.sh`, the same address or another) and join it on each computer (`nightdrive hub join URL`).

- **At the same address** the sync stops when it notices another Hub there, since a machine given the old one's name
  would answer the same way. The top bar shows a red shield and Settings › Hub says so. Joining again (*Use the new
  Hub…* there, or `nightdrive hub join URL`) says whose machine it is and asks before syncing.
- **[Ask Claude on the Hub](#ask-claude-on-the-hub)** has nobody to ask, so it stops syncing too. Once a computer has
  joined the new Hub, run `nightdrive hub setup you@server ask on` again there: it points it at the Hub that computer
  syncs with.
- **Filling it:** the first computer fills the new Hub, and the others add what only they have. Nothing is deleted on
  any of them, even a task deleted while the Hub was gone (it comes back: delete it again).
- **Changes:** each computer remembers what its files were before, so a task changed on only one computer takes that
  change everywhere; only one changed on two is merged or kept twice, as above.

## Backup and restore

The Hub keeps every version of every file. Each night it lets go of versions replaced over 90 days ago, copies its
data to `~/nightdrive-hub-backup` on the same machine, and checks the data. `install-server.sh` sets this up; a run
that finds a problem shows in `systemctl --user --failed` there.

That copy guards against mistakes, not against losing the machine. To have it elsewhere too:

- **A Hub's machine with Nightdrive**: [`nightdrive backup`](backup.md) there takes it along every day.
- **Without** (a server): `install-server.sh --offsite REPO` there sends it with [restic](https://restic.net) after
  each nightly run, to a server over SSH (a Hetzner Storage Box), S3 or another disk. Setting it up and getting the
  Hub back from it: the Hub's [README](https://github.com/nightdrive-sh/nightdrive-hub#off-the-machine). **Save the
  password it makes** in your password manager. "Unknown option: --offsite" means older Hub code: get the newer
  first ([Updating the Hub](#updating-the-hub)). Settings › Hub and `nightdrive hub status` say when it last went; the
  top bar shows a red box with a cross once none has in 3 days.

The commands, on the Hub's machine:

```sh
cd ~/.local/share/nightdrive-hub
python3 -m hub doctor --data ~/nightdrive-hub [--fix] [--json]    # is the data whole?
python3 -m hub backup --data ~/nightdrive-hub DEST [--json]        # a copy, brought up to date
python3 -m hub restore DEST --data NEWDIR [--json]                 # a Hub again from a copy
python3 -m hub prune --data ~/nightdrive-hub [--days 90] [--dry-run] [--json]
```

You need a backup only when the computers lost their files too, or for an old version.

- **Restoring:** restore into a new folder, then stop the Hub (`systemctl --user stop nightdrive-hub`), put the folder
  in place of `~/nightdrive-hub`, and start it again.
- **After it:** a restored Hub gets a new id, so each computer is joined to it again (above) and syncs with it as with a
  new Hub: nothing is deleted, and an edit made after the copy isn't rolled back to the copy's older version.

A new Hub, or one restored from an older copy, doesn't add to the copy an earlier Hub left in `~/nightdrive-hub-backup`:
the first night it moves that copy whole into `~/nightdrive-hub-backup/_earlier/<date>-<id>` and starts a new one
beside it. Restore from that folder like from any copy; nothing in it is pruned. Delete it once you no longer need it.

`doctor --fix` (with the Hub stopped: `systemctl --user stop nightdrive-hub`) puts right what it can and moves any
file edited by hand under `~/nightdrive-hub/.doctor/`. Damaged content it can't put right; the computers have it, and
restoring a copy or a new Hub has them send it again.

A file whose content the Hub lost (a disk fault) stops nothing else: the Hub starts and serves the rest, and a computer
skips that file, which `nightdrive hub status` names. A copy without it restores the rest and lists what is missing.
A new Hub gets the file from the computers at once.

## Ask Claude on the Hub

Optional: Ask Claude also works while your computer is off, on the Hub's machine, with only Tasks, Notes, Inbox and
Podcasts.

```sh
nightdrive hub setup you@server ask on   # or here; --limit N requests a day (default 30), --new-token
nightdrive hub setup you@server ask off
```

`ask on` checks the machine first and lists what it will do before anything changes. That machine needs systemd 250 or
newer (EL9 is fine) and Claude Code installed for your user (`curl -fsSL https://claude.ai/install.sh | bash`): each request runs the newest
version in `~/.local/share/claude/versions` there (to go back to an older one, remove the newer). SELinux can stay enforcing. If the service doesn't start, `ask on` says why.

- **What runs:** `nightdrive-hub-ask`, a system service that runs as your user beside the Hub, not inside it. It is a Hub
  client like a computer, named `hub`, with its own copy of Tasks, Notes, Inbox and Podcasts in
  `~/.local/share/nightdrive/hub-ask/home`.
- **Its sync:** before and after each request, with the Hub (address and id) this computer synced with when you ran
  `ask on`. A sync that fails is said in the conversation. The first one fetches everything and goes on in the
  background; until it is done, answers say that they may miss something.
- **What Claude may do:** a request runs `claude -p` as the desktop's Ask Claude does, but with only these tools. Claude
  can read and change, but not delete, run commands, use the web or reach Mail, Deck or devices; secrets stay hidden
  from it. In [Podcasts](../plugins/podcasts/README.md) it finds podcasts in Apple's directory, subscribes and puts
  episodes in Up Next, which your phone plays. A service set up before Podcasts needs `ask on` again for that.
  Every change can be undone: ask Claude to undo it.
- **Who gets in:** `tailscale serve` on port 8471 (`https://server.tailnet.ts.net:8471`), for your own Tailscale login
  only, as with the Hub.
- **The token:** `claude setup-token` runs on this computer (a sign-in in the browser), and you paste the token it
  prints. It is a long-lived token that uses your Claude subscription. It goes over ssh to that machine and is
  encrypted there with the machine's own key (`systemd-creds`) into `/etc/credstore.encrypted/nightdrive-hub-ask.claude-token`.
  Only systemd decrypts it, for this service alone. Running `ask on` again keeps the token unless you add
  `--new-token`.
- **Limits:** at most 30 requests a day. The service is sandboxed: it sees only its own folder and Claude Code (read
  only), not the Hub's data or the rest of your home.
- **Turning it off:** `ask off` removes the service, the token's file, the serve on port 8471 and the copy. The token
  itself stays valid until you revoke it at [claude.ai/settings/claude-code](https://claude.ai/settings/claude-code).
  Do that if the machine may have been compromised.
- **Its log:** `sudo journalctl -u nightdrive-hub-ask` on that machine.

## Reminders on the Hub

Optional: a [reminder](reminders.md#reminders) set for a time, or for your phone coming to a location or leaving it, comes to your phone ([Companion](companion.md)) from the
Hub's machine when your computer is asleep, off or out of reach.

```sh
nightdrive hub setup you@server rules on   # or here
nightdrive hub setup you@server rules off
```

`rules on` checks the machine first and lists what it will do before anything changes. That machine needs
python3-cryptography; nothing there needs sudo. Settings › Hub shows whether it is on.

- **What runs:** `nightdrive-hub-rules`, a user service beside the Hub and a client of it like your computers. Its code
  (a few files) is in `~/.local/share/nightdrive/hub-rules`.
- **Once, not twice:** the Hub waits a minute past the time and sends a reminder only when its computer hasn't told it.
  One you cancel never comes. A computer that was cut off from the Hub for that minute may tell it too.
- **On waking:** the computer asks the Hub (20 seconds at most) before it shows a reminder that came meanwhile. It shows
  until Done there, and the phone isn't told again. *Done* and *Later* pressed on the phone go
  through the Hub when the computer doesn't answer, and the computer does them as it wakes: one done on the phone never
  shows there. The phone needs the Hub's address (its computers' screen › Hub).
- **Which reminders:** those with a time, and those on arriving at or leaving a [location](reminders.md#locations) once
  Companion on the phone watches it: about a minute after the phone tells. Waking and login happen on the computer. Do Not
  Disturb on a computer that is off doesn't hold them.
- **Another machine:** `rules on` there moves it, even when the old one is gone; what is left on the old one sends
  nothing. A computer that leaves the Hub takes its reminders along.
- **Which phone:** the ones with *Notifications* on for the computer that has the reminder.
- **What the Hub has:** every computer's waiting reminders and the keys that notify its phones, unencrypted on its disk
  as everything there. What goes to the phone is end-to-end encrypted.
- **Updating:** `nightdrive update` copies newer code there over ssh, or lists the command when it can't, or
  when the address is new to this computer (`nightdrive hub setup you@server rules update`, once). After the Hub is set up again, run `rules on` again.
- **Its log:** `journalctl --user -u nightdrive-hub-rules` on that machine.

## Rules on the Hub

A [rule](signals.md#on-the-hub) marked for the Hub runs on the Hub's machine and never on your computer, so it works with
the computer off: "at 22:30 turn the hall light off", "when the leak sensor goes on, tell my phone", "when I come home,
turn the hall light on". Rules by a time or a location that only notify need nothing more than `rules on` above. Those with Home Assistant need a service of their own:

```sh
nightdrive hub setup you@server rules ha on    # or here; --new-token asks for another token
nightdrive hub setup you@server rules ha off
```

- **A Home Assistant user for it:** make one that isn't an administrator (Settings › People › Users), sign in as it, and
  create a long-lived token under its profile › Security. An administrator's token isn't taken. Home Assistant has no
  finer rights: with that token anyone could switch any device, so it is kept as follows.
- **The token there:** encrypted with that machine's own key (systemd-creds). Only the service reads it, under a user that
  exists only for it. It isn't synced or kept on your computer, and that machine's root could still get at it.
- **Needs there:** sudo (it asks), systemd 250 or newer, the system's Python 3, and a way to Home Assistant: https, or
  plain http over Tailscale. `ha on` tries your computer's Home Assistant addresses from there, but not
  `localhost`: on a shared machine anyone could answer at that port. Home Assistant on the Hub's own machine needs https.
- **By a location:** your phone's coming and going, told by Companion on it or by a computer at home that
  [notices it](reminders.md#a-computer-that-stays-home), once whoever tells it. A phone that found no network for 10
  minutes switches nothing any more; a notification still comes within an hour.
- **When something fails:** your phone is told once. Nothing is tried again later, so no light comes on hours late: a
  time that passed over two minutes ago with the service stopped is skipped, and so is a change the Hub finds only after
  a longer break. A device that was away by itself (its battery, its network) and comes back changed counts as changed
  then, as in Home Assistant's own automations. Home Assistant out of reach for 15 minutes
  is told too, when a rule waits for its states.
- **With the Hub's machine off** these rules don't run anywhere.
- **Updating:** `nightdrive update` lists `nightdrive hub setup you@server rules ha update`, as it needs sudo.
- **Its log:** `sudo journalctl -u nightdrive-hub-home` on that machine.

**The Hub moved to another machine:** the token doesn't move with it. On the new machine run `rules on`, then
`rules ha on` with a new token. On the old one run `rules ha off` and `rules off`, and delete the old token in Home
Assistant. An old machine you can't reach stops its rules, and tells your phone, once the old Hub has been gone for an hour.

**A computer that is no more** (lost, or installed anew) leaves its rules running. `nightdrive rules hub forget` lists
the other computers with rules on the Hub, and with a name after it stops that one's.

## Chat on the Hub

[Chat](../plugins/chat/README.md) (a prototype) can keep its connection on the Hub's machine, so your channels stay
joined with every computer off, and each computer shows the same channels, history and what you've read.

```sh
nightdrive hub setup you@server chat on   # or here
nightdrive hub setup you@server chat off
```

`chat on` checks the machine first and lists what it will do before anything changes. This computer needs Go and git
(`sudo dnf install golang git`): it builds [soju](https://codeberg.org/emersion/soju), the IRC bouncer Chat uses, for
that machine.

- **What runs:** `nightdrive-hub-chat`, a user service beside the Hub: soju, unmodified, with its licence (AGPL-3.0)
  and where its source is in `~/.local/share/nightdrive/hub-chat/bin`, and a small client that sends mentions and
  private messages to your phone. Its data (the history) is in `…/hub-chat/soju`.
- **Who gets in:** `tailscale serve` on port 6697 (one sudo step), TLS with the machine's certificate, for your
  tailnet; soju's password, which Chat made, guards the rest. Every computer gets it through the Hub, so Chat on
  each one connects there when it opens, with nothing to type.
- **Moving in:** the computer you run `chat on` from moves its own soju there whole: networks, channels, reserved
  names, history. Every other computer moves its networks, channels, reserved names and read markers the first time
  Chat opens there; its own history stays on it, not shown.
- **Your phone:** a mention or a private message goes to [Companion](companion.md) after a minute, unless you read it
  on a device meanwhile, and never from a channel you muted. It needs Companion's notifications on a computer, and
  python3-cryptography on the Hub's machine.
- **Updating:** `nightdrive update` builds the Hub's soju again when Nightdrive raises its version (a security fix),
  over ssh to where `chat on` reached it, and restarts it; where it can't (no key for ssh, no Go), it lists the command
  (`nightdrive hub setup you@server chat update`). `chat on` again brings Nightdrive's code there too; both keep the
  password and the history.
- **Limit:** after `chat off` each computer goes on with its own soju as it was; what it got meanwhile isn't moved
  when `chat on` comes again.
- **Turning it off:** `chat off` stops the service and removes the serve; every computer goes back to its own soju.
  The history stays on that machine.
- **Its log:** `journalctl --user -u nightdrive-hub-chat` on that machine.

## Limits

- Only your own Tailscale user gets in. The traffic is encrypted; the files on the Hub's disk are not.
- How the client works and what it keeps where: [config/hub/README.md](../config/hub/README.md).

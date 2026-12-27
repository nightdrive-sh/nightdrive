# Signals

Nightdrive's events go into one stream, the signal bus: the computer is about to sleep, mail came, a session waits for
you, a download finished. You can follow it in a terminal, your scripts can send to it, and rules act on it:

- "When Matti replies, tell me."
- "When the computer is unlocked at home, play music quietly and dim the living room."
- "Before I put the computer to sleep, remind me to put the phone on the charger."

```sh
nightdrive signals watch                 # every signal from now on, as it comes (Ctrl+C stops)
nightdrive signals watch 'mail.*'        # only these: a * stands for a word, the last one for the rest
nightdrive signals emit user.hello name=Matti count:=3
```

In a window, the Logs app (Install › Recommended) follows them too, filtered by words and with each rule that fired
under its signal: `logs open signals`. With Logs installed, a failing service's notification (`unit.failed`) opens its
log there, at the failed run (its `at`); without it, the journal in a terminal.

## What sends signals

`nightdrive signals list` has them all, with their data. [Signals in detail](#signals-in-detail) has more on the ones
rules use most.

**The desktop**

- Sleep and wake, lock and unlock, the lid, and whether you are at the computer.
- Sleep, Lock, Log out, Restart, Shut down, Do Not Disturb, Game mode and Low power, as requests a rule may stop.
- Claude Code sessions starting, asking you, finishing and ending.
- Devices, the network and locations (below); the battery's charge (`battery.level`, at most once a minute); each sound
  output's volume and mute (`audio.volume`, `audio.muted`); each Tailscale device online or not
  (`tailscale.peer.online`, asked every minute).
- How it is set: the keyboard layout in use (`keyboard.layout`), a theme you change (`theme.changed`), Night Light
  (`nightlight`), and the sun rising and setting (`sun.rise`, `sun.set`) at your time zone's city, as Nightdrive knows
  no location of its own.
- A dictation sends `dictation.done` with its length, never its words; an Ask Claude turn sends `askclaude.answered` as
  it ends.
- Another of your computers looking at this one's screen through `nightdrive connect` sends `screen.viewed` (who, and
  when it stops).
- A screenshot asks first (`screenshot.request`: a rule may stop it) and sends `screenshot.taken` with its picture.
- A screen recording sends `screen-recording.started`, and `screen-recording.stopped` with its video.

**Apps**

- Mail: new and sent mail (its README › Notifications).
- Recorder: a recording started, paused, saved (`recording.done`) and transcribed.
- Deck: the track, whether it plays, a like and the music running out.
- Ferry: what arrives and what you send (never a text's words).
- Inbox: a message new, updated, read and archived.
- Calendar, Tasks, Notes and Contacts: their events' times and their changes (each one's README › Signals).

**Plugins**

- Controllers: each knob, pad and button of a Launchkey (`launchkey.pad.5`) and of an Xbox controller (`xbox.a`); its README › Signals.
- Garage: a VM started, up or stopped, and a snapshot taken.
- Forge: a 3D print started, paused, done or failed, and what the printer does.
- Files: a long copy or move done.
- Games: whether a game runs.
- Logs: an error in a log you picked (`log.error`).
- LocalSend: files received.
- AirPlay Receiver and Screen Mirroring: whether they stream.
- Network Drives: a drive mounted or failed.
- Home Assistant: the states of the entities a rule names, and only those (its README › Signals).

**The system**

- A program crashed (`app.crashed`, with crash reports off too).
- A Mac's graphics stopped (`graphics.stuck`), told on the phone ([what to do](mac.md#when-the-graphics-stop)).
- A Nightdrive service failed or works again (`unit.failed`, `unit.recovered`).
- A disk is almost full (`disk.low`, checked every 10 minutes, with a notification).
- A backup done or failed.
- A Nightdrive update waiting or installed, and whether a restart is needed after one (`reboot.required`).
- Software or a plugin installed or removed through `nightdrive software` and `nightdrive plugins`.

## Commands

| Command | |
| --- | --- |
| `signals watch [PATTERN…] [--json]` | Every signal from now on: its time, topic, data and sender. `?` before a topic marks one that isn't in the catalogue (a typo, or a script's own). Waits for the bus if it isn't running. `--json`: each signal as a JSON line, for `jq`. `--recent N`: the last N first, with nothing lost between them and the stream |
| `signals emit TOPIC [KEY=VALUE…]` | Sends one. `KEY=VALUE` is text, `KEY:=JSON` a number, `true` or a list; `--json '{…}'` gives the data whole. `--state` makes it a state (below), `--key K` says which one it is about (below), `--src NAME` says who sent it (`cli`), `-q` stays quiet when the bus isn't running. Never waits: with no bus it fails at once (exit 1) |
| `signals recent [-n N] [PATTERN…] [--json]` | The last N (50) the bus remembers |
| `signals state [PATTERN…] [--json]` | Each state's latest value |
| `signals list [PATTERN…] [--json]` | The catalogue: every signal Nightdrive sends, what it means and its data |
| `signals held [--json]`, `signals decide ID go\|cancel` | The requests a rule holds now, and the answer its card would give |
| `signals reload` | The bus reads its catalogue and the rules again: after editing a plugin's `signals.json` (an update, `plugins install`/`remove` and Tasks' Land do it themselves). An external plugin's joins once it is installed |
| `alarm TEXT`, `alarm list`, `alarm ack ID\|all` | Raises an alarm, lists the ones up, acknowledges (Rules, below) |
| `power sleep\|lock\|logout\|restart\|shutdown` | Does it, as the Power dialog does, asking the rules first (below). `--by WHO` says what asked (a rule can check it), `--dry-run` only asks and prints the answer, `--json` |

Your own scripts use `user.*` topics: `user.backup-done`, `user.build.failed`. A topic is lower case words joined by
dots (letters, digits, `-` and `_`).

## What a signal is

One JSON line: `{"v":1,"t":"mail.new","kind":"event","id":"a1b2c3d4","ts":1764246662.12,"src":"mail","data":{…}}`.
`kind` is one of

- **event**: something happened (`wake`, `mail.new`).
- **state**: a value that holds until the next one (`power.ac`, `dnd`, `place.current`). The bus keeps each one's
  latest, so `signals state` tells how things stand without waiting for a change.
- **request**: an action asked for that a rule may hold or cancel before it happens (`sleep.request`). The Power
  dialog, the launcher's Power, ⌘⌃L, the companion's Lock and `nightdrive power` ask first, then do it themselves on
  `go`.
  - With no rule that takes ~10 ms. With no bus, or no answer in 300 ms, the answer is go, so the bus can never keep a
    button from working.
  - `signals emit sleep.request` only asks and prints the answer, `go` (exit 0) or `cancel` (exit 1).

A signal may have a `key`: which one of many it is about (the display `DP-1`, a sound output, a VM). The bus keeps a
state's latest value per key, so two displays don't overwrite each other, and `watch` shows it in brackets.

## Rules

A rule waits for a signal and does something when it comes, without Claude: Nightdrive runs it. The easy way to make
one is to ask Claude in a sentence; it knows the signals and makes the rule. You can also write one with `nightdrive
rules add`:

```sh
nightdrive rules add mail.new --if 'from contains matti' --notify 'Matti replied' --body '{subject}'
nightdrive rules add unlock --while 'place.current place eq home' --once --expires 23:00 \
  --tool deck_control --args '{"action": "play"}' --tool home_assistant_brightness \
  --args '{"entity": "light.living_room", "brightness": 25}'
nightdrive rules add clock --at 18:00 --days sun --remind 'Bins out tomorrow'
nightdrive rules add session.status --while 'session.status status eq waiting' --for 10m --notify 'A session waits'
nightdrive rules add mail.sent --if 'to contains matti' --unless 'mail.new thread eq {thread}' --within 3d \
  --remind 'No reply from Matti: {subject}'
```

| Part | |
| --- | --- |
| `ON` | The signal's topic (`mail.new`) or a pattern (`mail.*`). `clock` with `--at HH:MM` and `--days mon,fri` is a time of day that comes again; one the computer slept over comes as it wakes, if less than an hour late |
| `--if 'FIELD OP VALUE'` | A field of the signal: `from`, `device.name`, or `@key`, `@src`, `@ts` (its Unix time: `@ts ge …` is not before then). Ops: `eq`, `ne`, `contains`, `glob`, `in` (a JSON list), `lt`, `le`, `gt`, `ge`, `exists`. Text compares without case |
| `--while 'TOPIC[@KEY] FIELD OP VALUE'` | A state that must hold when the signal comes (`place.current place eq home`). One the bus hasn't seen since it started doesn't hold. Without `@KEY`, a state of the rule's own topic is the signal's own (that session, that app) |
| `--for TIME` | Fires once its conditions have held that long (`90s`, `10m`, `2h`), counted for each session or app on its own. A restart of the bus doesn't reset the count |
| `--unless 'TOPIC [FIELD OP VALUE]' --within TIME` | Fires only when that signal doesn't come within TIME (`3d`) after its own (below). `{field}` in VALUE is its own signal's |
| `--notify TITLE [--body TEXT]` | A notification. `{field}` in any text is the signal's value |
| `--phone` | After a `--notify`: on your phone too ([below](#on-your-phone)) |
| `--remind TEXT` | The Remind banner, open until its Done (`remind open`); each firing replaces the rule's last one still open |
| `--claude TEXT [--to SESSION]` | A message to a Claude session, or a new one, as `nightdrive schedule` sends one |
| `--run 'COMMAND ARGS'` | A command, without a shell; the signal is in `$NIGHTDRIVE_SIGNAL` as JSON |
| `--tool NAME [--args JSON]` | One of Nightdrive's tools for Claude by its name (`deck_control`, `home_assistant_brightness`, `sound_volume`…), run as its own command, without Claude. Its arguments are checked when the rule is added |
| `--once`, `--expires WHEN`, `--on-expire TEXT` | Fires once; is removed at WHEN (`2h`, `23:00`, `2026-12-24 18:00`), with a notification if you give one |
| `--alarm TEXT` | An alarm: a big card on the main display and a sound every 20 s until you acknowledge it, through Do not disturb. Its title is the rule's `--label` |
| `--hold TEXT` | On a request only: before it happens, a card on the main display shows TEXT with Cancel and the action (Sleep, Lock…); Enter goes on, Esc cancels, and after a minute it goes on by itself |
| `--hub` | The Hub's machine runs it, not this computer (below) |
| `--login` | On a state: fires on how it stands as you log in too, not only when it changes (below) |
| `--instead` | Nightdrive's own notification for that signal doesn't show when this rule fires (below). On a request, the request doesn't happen and the rule's actions do |

### Rules from Claude

Claude has tools for all of this (Settings › Claude › Access › Signals and rules). It reads the catalogue and makes the
rule from your sentence: "when I get home, play Foo Fighters quietly and dim the living room lights" is one rule.
Nightdrive's card shows it whole, in words, before it is made; then it runs without Claude.

- Claude sees the latest signals only of the areas it may read without asking, and so too what a rule made of one: an
  alarm's text ("Matti: {subject}") or a wait for a reply is hidden from it when Mail is.
- It can remove rules and acknowledge alarms; a rule that runs a command asks each time.

### How a rule runs

- Actions run in the order given.
- `--remind`, `--claude` and `--run` wait for the screen to be unlocked (a day at most, then a notification says it
  failed); notifications and tools don't.
- A rule fires at most 10 times at once and 10 a minute after.
- Each firing passes the bus as `rule.fired`, and a failed action leaves a notification.

A rule on a state fires when it changes. The same value sent again (as a sensor does when it starts) fires nothing, nor
does the first value each state has as you log in, as nothing changed: "when the charger is plugged in" doesn't fire if
it already was. A `--for` count starts from that first value all the same.

With `--login` the first value fires too: `nightdrive rules add place.current --if 'place eq work' --login --run
'systemctl --user start lan-mouse.service'` starts Lan Mouse on getting to work and on logging in there.

### On your phone

"Send a notification to my phone when Matti replies" makes a rule whose notification comes to your phone and to the
computer; `--phone` after `--notify` does it from a terminal:

```sh
nightdrive rules add mail.new --if 'from contains matti' --notify 'Matti replied' --body '{subject}' --phone
```

- It needs [Companion's notifications](companion.md#away-and-notifications) on a phone; without them the rule isn't
  made, and you are told what to turn on.
- It comes also while you are at the computer, but not in Do Not Disturb, nor while the computer sleeps or is off. What
  must come then runs on the Hub (below).
- The phone gets at most 10 an hour from one rule; the rest show on the computer only.

### On the Hub

With `--hub` a rule runs on [the Hub's machine](hub.md#rules-on-the-hub) also while this computer is off, and never on
this computer:

```sh
nightdrive rules add clock --at 22:30 --hub --tool home_assistant_set --args '{"entity": "light.hall", "state": "off"}'
nightdrive rules add home_assistant.state --if 'entity eq binary_sensor.leak' --if 'state eq on' --hub --notify 'Water!'
```

- **Marking one:** `rules hub ID on` moves a rule there and `off` back. So does Settings › Behaviour › Your rules, or
  Ctrl+Enter on it in the launcher. Claude can mark one as it makes it.
- **It waits for** a time (`clock`), a Home Assistant entity, or your phone at one location (`place.arrive` or
  `place.leave` with `--if 'place eq home'`: never the computer's own Wi-Fi there); a `--while` is an entity's state.
  Every other signal is known only on the computer.
- **It does** a notification on your phone, and in Home Assistant only this, by the entity's id: on and off (lights,
  switches, fans, thermostats, media players, helpers), brightness, closing a cover, locking a lock, running a scene
  or a button (which may open something, as may a switch wired to a door: those are for you to leave out). No unlocking or opening, not in a scene either (one that doesn't tell what it sets, as some integrations' don't, isn't run), and no script, automation, command or Claude, whatever
  Access allows.
- **A time** is by the clock of the computer that made the rule, also when the Hub is in another time zone.
- **Removed or moved back**, it runs on the Hub until the next sync: seconds, or until this computer is online again.
- `rules list` says when it last ran and what failed.
- When Home Assistant alone can do it all (its sensor, its light), its own automation is the better place: Claude can
  make one. A rule on the Hub is for what needs your phone's notification or sits with your other rules.

### Looking after rules

- `rules list`, `show ID`, `remove ID` (then `restore ID`) and `rules test TOPIC key=value` (which rules would fire
  now); `--json` everywhere.
- The launcher's Tools › Rules lists them too, with the alarms up (Enter acknowledges) and the default notifications
  (Enter mutes one). Enter twice on a rule removes it, Ctrl+Enter moves one the Hub can run there or back. Settings › Behaviour has the rules and the default notifications too.
- `rules remove all` removes your own rules (Claude's too), not reminders, scheduled commands, Mail's watches or quick
  tasks' rules. The last 20 removals can be restored, each with everything it took.

The rules are kept in `~/.local/state/nightdrive/rules.json`; `rules add --rule JSON` takes one whole, in the form
`list --json` shows.

- A rule edited there by hand into something the bus can't use (no `id`, a wrong type) is left out but stays in the
  file; `rules list` and the journal say why (`journalctl --user -u nightdrive-signals`).
- If the whole file isn't valid JSON, no rule or reminder runs until it is fixed. The next one added starts a new file,
  keeps yours as `rules.json.broken-TIME` beside it, and a notification says so.

### Schedule, reminders and Mail's watches

`nightdrive schedule` and `nightdrive remind` keep theirs as rules too (`schedule-ID`, `remind-ID` in `rules list`,
with the row in `row`). Make and change them with those commands, which keep their missed ones, **Run** or **Skip** and
the week's limit; `rules remove ID` takes one away as `cancel` would.

- A time comes as `timer.fired` from the row's own timer; the other triggers are `wake`, `login`, `place.arrive` or
  `place.leave`, and `--from` is `@ts ge`.
- Each runs once, whoever starts it: it is taken out of the rules before it acts. Under the lock it is marked `unlock`
  and waits, however long, so a session that ends first leaves it for the next login.
- With the bus down its timer runs it itself, and a login runs what is still due; a wake or a place passed while the bus
  was down waits for the next one.

Mail's watches (Claude's `mail_watch`) are rules too, `mail-ID` on `mail.new`. Make and stop them with `nightmail
watch` or Claude's tools.

- Mail resolves the watch's notmuch query as it sends the signal and names the watches a message wakes in its
  `watches`; the time-out is the rule's expiry.
- They are claimed as schedule's rows are, so the waking and the time-out act once between them. With the bus down Mail
  runs the rule itself.

### When something doesn't happen

A rule with `--unless` fires when something does *not* happen: "if Matti doesn't answer in 3 days, remind me" is the
last example above.

- Each `mail.sent` starts a wait (`rule.wait.started`). A `mail.new` in the same thread within 3 days cancels it
  (`rule.wait.cancelled`); otherwise the rule's actions run then, with the sent message's fields.
- A wait is kept in the rules file (`wait-ID` in `rules list`), so it outlives a restart. One whose time passed while
  the bus was down fires as it starts, but a signal that passed meanwhile doesn't cancel it.
- Another start for the same thing starts its wait again: a rule on `backup.done` unless `backup.done` within `3d`
  tells you when backups stop.
- `rules remove wait-ID` cancels one; removing the rule removes its waits too (`restore` brings them back).

### Alarms

An alarm is for what a notification isn't enough for ("alarm me when Matti replies"): it sounds under the lock too,
and its card waits until you are back. `nightdrive alarm TEXT [--title T]` raises one by hand or from a script,
`alarm list` shows the ones up and `alarm ack ID` (or `all`) acknowledges, as the card's button does.

### Before sleep

"Before I put the computer to sleep, remind me…" is a hold on `sleep.request`: `nightdrive rules add sleep.request
--hold 'Phone on the charger'`.

- Closing the lid or an idle sleep asks nothing, as logind sleeps at once: then the text comes as a reminder banner
  after waking, once you have unlocked.
- With the top bar not running there is no card, so the request goes and the text comes as a reminder.
- A rule on `sleep.before` (the computer is about to sleep, for whatever reason) gets a moment, under a second, to
  start before the sleep; with none the sleep waits for nothing.

### Default notifications

Nightdrive's own notifications about things that happen are rules too, the default ones: `rules list` shows them after
yours, as `default:TOPIC`. `rules mute default:mail.inbox` turns one off (`unmute` back on), and a rule of your own with
`--instead` replaces it, say with a louder one for one sender only.

The desktop's are among them: Bluetooth (`bluetooth.connected`, `.disconnected`), the internet (`network.down`,
`network.portal`), the battery (`battery.low`), a wireless device's battery (`device.battery_low`), a service that keeps
failing (`unit.failed`), a sleep that failed (`sleep.failed`) or that a program holds off (`sleep.held`), a restart or
shutdown that was refused (`restart.held`, `shutdown.held`), a Nightdrive update (`update.available`) and, with crash
reports on, a crash (`app.crashed`).

What only answers something you just did (Copied, a setting that couldn't change) and a question waiting for your
answer (Claude's permission requests, Bluetooth pairing) stay plain notifications.

## Signals in detail

### Claude Code sessions

Sessions pass as the bottom bar sees them (whether it shows or not): `session.started`, `session.waiting` (`reason`
question or permission), `session.done` (its last line signs off with ✅), `session.ended`, and the state
`session.status` per session. Each carries `name`, `dir` and `task`, the task number in its name.

- "Alarm me when #3747's session is done" is `nightdrive rules add session.done --if 'task eq 3747' --alarm 'Done'`.
- Nightdrive's confirmation card for Claude's tools passes `claude.card.waiting` and `claude.card.answered`, to take it
  to your phone while it waits.

### Notifications

Every notification an app shows passes as `notification.received` (`app`, `summary` the title, `body` the text,
`urgency`). "When Slack mentions Nightdrive, alarm me" is `nightdrive rules add notification.received --if 'app eq
slack' --if 'body contains nightdrive' --alarm 'Slack: {summary}'`.

- Nightdrive's own from rules and alarms don't pass, so a rule can't set itself off.
- Claude sees it as Access › Notifications lets it read the notifications themselves, without the apps hidden there and
  Mail's blocked mail.

### Windows and apps

Windows and apps pass as Hyprland sees them: `app.opened` and `app.closed` (an app's first window opened, its last
closed; `app` its name, `class` the window class), `window.opened`, `window.closed`, `window.urgent`, and the states
`window.focused`, `window.fullscreen` and `workspace.changed`.

- "When Zoom closes, turn Do Not Disturb off" is `nightdrive rules add app.closed --if 'app eq zoom' --tool
  notifications_dnd_off`.
- Claude sees a window's `title` as Access › What's on screen allows, the rest as Apps and files does. A window Claude
  never sees (a password manager, a private browser window) has none on the bus at all.

### Microphone and camera

They pass as PipeWire sees them: the states `mic.in_use` and `camera.in_use`, one per app (`app`, `on`), true while it
records and false once it stops.

- Nightdrive's own level meters, sound filters and what records the speakers' sound don't count. An app that opens the
  camera itself, not through PipeWire, isn't seen.
- "When I'm in a call, turn Do Not Disturb on" is `nightdrive rules add mic.in_use --if 'on eq true' --for 10s --tool
  notifications_dnd_on`: the microphone on for 10 s, not a voice message's moment.

### Do Not Disturb, Game mode and Low power

They are requests: `dnd.request`, `gamemode.request` and `lowpower.request`, so a rule can hold or cancel one. Each
carries `on` and `by`: key, menu, launcher, games, game, companion, notification, claude or command.

- They come from F6, the menus, Settings, Games, the companion, Claude's tools and `nightdrive notifications dnd`,
  `game-mode` and `low-power` (`--by WHO`).
- By `game` is Game mode set to While playing, as a game starts or ends; the choice itself is the state
  `gamemode.mode`. The charger turning Low power off asks nothing.
- Their states `dnd`, `gamemode` and `lowpower` (`on`) change whatever changed them, a profile set in another app too.
- "When Do Not Disturb goes off, tell me what came" is `nightdrive rules add dnd --if 'on eq false' --claude 'Do Not
  Disturb went off: tell me in short what notifications came while it was on'`.

### Devices

Devices pass as they change, never by polling:

- `display.added` and `.removed` (`name` the connector, `description` the model).
- `bluetooth.connected` and `.disconnected`, `usb.added` and `.removed`.
- `storage.mounted` and `.unmounted` (a disk or card, not the computer's own).
- `battery.low` (`level` low at 10 %, critical at 5 %; with a too weak charger in as well) and `battery.full` (or at the charge limit).
- `battery.charger_weak`: plugged in, but the battery drains (`percent`, `text`; `offered_w` and `drain_w`, null when not
  known), once per plugging in. No notification of its own.
- `device.battery_low`: a mouse's, keyboard's or headphones' (`name`, `kind`, `level` low at 20 %, critical at 10 %,
  `percent` null when the device tells only steps).
- The states `power.ac` (`on`), `audio.output` (`device`, `kind` speakers, headphones, bluetooth or airplay) and
  `time.zone`.
- Keep Awake's state `keep_awake` (`on`, `until`, and `held`, why a program keeps the computer from sleeping).

### Network, Companion and locations

- `network.up` and `.down`: the internet works or doesn't. A drop counts after 10 s, never at sleep or just after
  waking.
- `network.portal` (a sign-in page wants you), `vpn.up` and `.down`, `tailscale.up` and `.down`, and the state
  `wifi.ssid`.
- `phone.notify` (`title`, `body`, `by`): a notification asked for on the phone. It fires no rule.
- Companion: `companion.connected` and `.disconnected` (`device` its Tailscale name: ipad, iphone) and the state
  `companion.active` (`on`) per device. A device back within 2 minutes of a drop (a network change, the app in the
  background) was never away, and one never seen before (`new`) shows a notification.
- Locations (`nightdrive places`): `place.arrive`, `place.leave` and the state `place.current` (`place`, empty at none).
  "When the computer is unlocked at home" is `unlock` with `--while 'place.current place eq home'`.
- Your phone arrives and leaves too, once it watches the locations ([Reminders](reminders.md#locations)): `by` in
  `place.arrive` and `place.leave` is `wifi` (the computer) or `phone`. `place.current` is the computer's location only, the
  phone's is the state `place.phone`. The one that tells first is the only one told, so a rule about the computer's own
  leaving goes on its state, `was` being the location before: `place.current --if 'was eq work' --if 'place ne work'`.
- `phone.home` and `phone.away` (`phone`, `place`): your phone alone, as a computer that stays home
  [notices it](reminders.md#a-computer-that-stays-home). They come in pairs, whatever the computer itself did.

`nightdrive signals list` has each one's data.

### Downloads

A download passes as `download.done` (`path`, `name`, `size`, `mime`) once it is whole in the Downloads folder (the one
in `~/.config/user-dirs.dirs`):

- when the browser renames its `.part` or `.crdownload` to the real name;
- for a file written there straight (wget, an app saving), once it is closed and unchanged for 2 s;
- a file moved in counts too; one renamed inside the folder, an empty or hidden one and what goes into its subfolders
  don't.

"When a PDF downloads, open it" is `nightdrive rules add download.done --if 'mime eq application/pdf' --run 'xdg-open
{path}'`.

## Limits and privacy

- The bus is one small process (`nightdrive-signals.service`, in the session), and nothing it does makes a sender
  wait: sending a signal takes under 10 ms as a command.
- It remembers the last 1000 signals and the latest of each state, in memory only: nothing is written to disk, and
  logging out forgets them.
- A restart of the bus forgets the signals but keeps the states (in `$XDG_RUNTIME_DIR`, which is memory too), and the
  sensors send again a state that changed while it was down, so `signals state` and a rule's `--while` hold across it.
- Each topic passes at most 20 a second; a flood beyond that is dropped and told in its log (`journalctl --user -u
  nightdrive-signals`). A state is never dropped: when it changes faster (focus, a slider), its latest value passes a
  few times a second, so the last one always arrives.
- Its sockets in `$XDG_RUNTIME_DIR/nightdrive/` are yours only.

## For plugins and scripts

A plugin describes the signals it sends in `signals.json` beside its `mcp.json`, and they join the catalogue (core:
`config/signals/*.json`). `nightdrive plugin check` checks the file.

```json
{"signals": [{"name": "localsend.received", "kind": "event", "area": "apps-files",
              "summary": "A file came over LocalSend.", "data": {"path": "the file"},
              "examples": ["when the photos arrive from my phone"], "source": "LocalSend's receiver"}]}
```

- `area` is the Access area (Settings › Claude › Access) that may read it, or `signals` for the desktop's own.
- `examples` are what a person would say, so Claude can pick the signal.
- `"hide_unless": {"field": "presence", "option": "presence"}` keeps a signal whose field is true from Claude unless the
  area's own choice is on in Access (Home Assistant's presence).
- A field more private than its signal names its own area, `"title": {"desc": "the window's title", "area":
  "screen"}`, and Claude sees it only when that area may be read.
- `"key": "name"` names the field that tells instances apart (the bus fills the signal's key from it).
- A state that changes fast says how often it may pass, `"coalesce_ms": 300`: its first value at once, then the latest
  once a period.
- `"sent_on": {"on": "day.first_unlock", "run": ["today", "invite"]}` is the default rule that sends a signal from
  another one (Today's morning invitation): on that topic the command runs, and muting the signal's notification stops
  it too.

### Its notification

`"notify": {"title": "{name} is done", "body": …, "icon": "lucide:check", "urgency": "normal", "actions": [{"label":
"Open", "run": ["xdg-open", "{path}"]}]}` is the notification Nightdrive shows for it, as a default rule the user can
mute or replace.

- Send the signal with `signals emit … --or-notify` (or `rules_defaults.emit_or_notify` from Python) instead of calling
  `notify-send`; with no bus running the same notification shows anyway.
- With an app's own icon as `icon`, `"glyph": "mail"` names the Lucide icon its quick task (the card's *Later*) shows.
- A button with `"click": true` is the click on the card. With `"if": "field"` it shows only when the signal has that
  field, and when two with `click` are left the first is the click.
- A notification that lives on after it shows (taken back, updated, its button answering the source) names its source,
  `"shown_by": "my-watcher"`. The bus leaves it to the source, which shows its own only when `signals shows TOPIC
  [--json DATA]` exits 0 (not muted, not replaced).

### Sending without the command

A sender inside Nightdrive calls `~/.config/hypr/scripts/signals emit …`, or sends a datagram itself to
`$XDG_RUNTIME_DIR/nightdrive/emit.sock` (one JSON signal; missing fields are filled in). The stream socket
`signals.sock` takes one JSON command a line, `{"op": "emit" | "watch" | "recent" | "state" | "request" | "decide" |
"held" | "alarm" | "alarms" | "ack" | "clients", …}` (`config/signals/broker.py` has the details).

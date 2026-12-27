# Reminders, scheduled commands and locations

A **reminder** tells you something later, a **scheduled command** runs something later (or gives Claude a message), and
a **location** lets either wait until you arrive somewhere or leave.

## When

Both take the same times, in the Launcher and in a terminal:

| When | |
|---|---|
| `15`, `90m`, `1h30m` | in that long, up to a week |
| `22:45` | at that time, the next one |
| `wake` | the first unlock after the computer next wakes |
| `login` | the next login |
| `"arrive work"`, `"leave work"` | on arriving at or leaving a [location](#locations) |

`--from 05:00` with a location means not before then: "when I get to work", said in the evening, waits for the morning.

Both wait over a logout or a restart, and nothing comes or runs behind the lock: it waits for the unlock.

## Reminders

Launcher › Tools › Remind: pick when or type it, write the message, Enter. Or `nightdrive remind 15 "Tea"`.

It comes as a banner at the top of the screen with a sound, apart from the notifications, and stays **open until Done**:

- **Later** waits again: 15 minutes, 1 hour or tomorrow at 9:00.
- **A two-finger swipe** closes the banner without Done. It comes back once in an hour, then at the next login, then
  only in the lists.
- **The open ones** are first in the Notifications menu, a red dot on its icon while there are any, and under Open in Tools › Remind (Enter
  twice: Done).
- **Make a task** (with Tasks on) turns it into a task due today.
- **The waiting ones** are in Tools › Remind too: Enter twice cancels one.
- **On your phone** they come with [Companion](companion.md#away-and-notifications), and with the computer asleep or off
  too once the Hub tells them ([Reminders on the Hub](hub.md#reminders-on-the-hub)).

One that came due while you were logged out shows at the next login. An arrival that hasn't come in a week comes anyway,
saying so. Claude sees your reminders and can set one or mark one done ("the bins are out").

| `nightdrive remind …` | |
|---|---|
| `WHEN "MESSAGE"` | sets one |
| `list`, `open` | the waiting ones; those that came and aren't done (`--json`) |
| `show ID` | one of either |
| `cancel ID`, `cancel all` | takes a waiting one away |
| `done ID`, `reopen ID` | marks one done, or open again |
| `later ID 15` | makes an open one wait again (`15`, `60` or `tomorrow`) |

## Scheduled commands

Launcher › Tools › Schedule: pick when or type it, write a command or a message to Claude, Enter. The row says how it is
read, **Run** or **Ask Claude**, and the row under it is the other reading. The waiting ones are listed there: Enter
twice cancels one, Ctrl+Enter runs it now.

```sh
nightdrive schedule 14:45 "make"
nightdrive schedule wake "start the morning's tasks"
nightdrive schedule "arrive work" --from 05:00 make
```

It runs once, and a notification says what ran and how it went. Its output is in
`journalctl --user -u 'nightdrive-*schedule-ID*'`. One argument is a shell line, several are words.

### A message to Claude

A line whose first word isn't a program is a message to Claude. `--run` or `--claude` decides it instead, and
`--dry-run --json` only says how it would be read.

- A new Claude Code session gets it, in a window of its own.
- `--to SESSION` gives it to a session you have (an id or a name from `nightdrive sessions`). A closed one is resumed
  with it. In a running one it is typed into its window: in kitty without the window or your keyboard, in another
  terminal after a 5-second warning.
- It isn't typed while that session waits for your answer or has a draft of yours in its input line (seen in kitty
  only). It waits up to 10 minutes, and then a notification says it wasn't sent.

Claude can schedule too, say to go on with the work in the morning. You allow each on the card, and the list shows it as
by Claude. Claude's own follow-ups, rounds it runs in the background as Ask Claude does, are listed and
cancelled here too ([Claude follows up](claude.md#claude-follows-up)).

### When it was missed

- One missed over a logout or a restart runs at login if it is under 12 hours late. An older one asks: **Run** or
  **Skip**.
- An arrival or a leaving that hasn't come in a week asks the same.

| `nightdrive schedule …` | |
|---|---|
| `WHEN COMMAND` | schedules one |
| `list` | the waiting ones (`--json`) |
| `run ID` | runs one now |
| `cancel ID`, `cancel all`, `uncancel ID` | takes one away, or gives it back |

## Locations

A location is a name for the Wi-Fi networks where you are, so your computer needs no location service. At the office, pick
Settings › Network › Locations › *network* › New location…, run `nightdrive places add work`, or tell Claude "this network is work".

Enter on a location lists its networks: `d` takes one off, and *Add another network…* adds one by its name. A network may be in two
locations (eduroam).

**Arriving** is joining one of the location's networks after 2 hours away, so a lunch nap doesn't count and a weekend
asleep does. **Leaving** is its network gone for 3 minutes.

**Your phone** can tell it too, so "when I come home" works with the computer at home all along: the computer
[notices it](#a-computer-that-stays-home) on its network, or the phone watches a circle itself. A circle is a centre and a
radius (150 m by default), and Companion on the phone watches it.

- Either one is enough, and when both tell the same arrival, it comes once.
- The phone's arrival counts after 10 minutes away, its leaving at once.
- [Maps](../plugins/maps/README.md#home-and-work) sets Home's and Work's by their address, which stays with the circle.
- Only "arrived" and "left" leave the phone, never where it is; a circle's centre does when you set it there.
  It stays in `places.json`: Claude sees that a phone watches the location, not the centre or its address.
- With the computer off, the phone (Companion's circle) tells the [Hub](hub.md). The reminder then comes to your phone
  from there when [reminders on the Hub](hub.md#reminders-on-the-hub) are on, else once the computer is on.
- A rule can tell them apart (`by`: `wifi` or `phone`; [Signals](signals.md#network-companion-and-locations)).

| `nightdrive places …` | |
|---|---|
| (alone), `here` | the locations and whether you're there; where you are (`--json`) |
| `add work` | names the network you're on |
| `add home "Koti" "Koti 5G"` | names others |
| `centre home 60.17 24.94 200` | the circle for your phone, its radius in metres (`--address=TEXT` shows it by its address); `centre home none` takes it off |
| `notice home iphone` | this computer notices the phone at home; alone, what it notices; `notice-off` ends it |
| `remove NAME`, `forget NAME SSID` | takes away a location, or one of its networks |
| `check` | notices arriving and leaving; runs by itself when the network changes, at waking, login and unlock |

They are kept in `~/.config/nightdrive/places.json`, and `journalctl -t nightdrive-places` shows the arrivals.

Reminders and scheduled commands are rules on the signal bus ([Signals](signals.md#rules)), and come once even with the
bus down.

### A computer that stays home

Settings › Network › Locations › *location* › Notice when you come and go: pick your phone, on the computer that stays there. Or ask
Claude for a reminder "when I come home", and it turns this on.

- Both need [Tailscale](../plugins/tailscale/README.md): that is how the computer knows your phone from the others on the
  network. Only your own phones can be picked. The phone needs no app of ours and no location permission.
- Coming home shows in a minute or two. Leaving takes about 6 minutes: the phone must be silent at home and answer from
  elsewhere, so one that sleeps, or is off for the night, hasn't left. One at home that turns to mobile data has.
- It works while the computer is awake on that network. What happened while it slept shows once it wakes.
- The choice is this computer's own (not synced). With a new router on a cable, pick the phone again.

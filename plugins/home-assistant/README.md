# Home Assistant

Your smart home on the desktop: lights, switches and scenes from the Launcher and the top bar.

| Keys | |
| --- | --- |
| Enter | Turn a device on or off; unlocking a lock or opening a cover (a garage door) takes a second Enter |
| ← → | Dim a light |
| Shift+Enter | Pin a device to the top bar's Home menu |

- Launcher › Home has your rooms, devices, scenes and scripts: Home Assistant's areas. With the [Home](../home/README.md) app installed, its groups instead, in its order, each with what its page shows (lights shown as one are listed one by one; sensors stay in the app), and an Open Home row; ⇧Enter still pins to the top bar.
- In the top bar's Home menu, a click switches a device and the scroll wheel dims it. The house fades while Home Assistant doesn't answer, and a right click opens Home Assistant itself.
- Give it several addresses (home, Tailscale, Nabu Casa), and it uses the first one that answers.

## Setting up

The installer asks for your Home Assistant addresses and a long-lived access token (in Home Assistant: your profile › Security; a 1Password op:// reference works too). Run it again to change them. Make the token as an admin: an ordinary user's works for everything but [Signals](#signals), and the installer says so.

A command whose answer doesn't come in 8 seconds (a slow lock, an automation with a delay) isn't sent again, as Home Assistant may still be doing it: the notification says it was sent with no answer yet.

An `http://` address sends the token as plain text, so it is used only on your home network: anywhere else, whatever answers `homeassistant.local` would get it. Away from home Home uses Tailscale or an `https://` address (Nabu Casa), so give it one of those too. An `http://` address on your tailnet (`ha:8123`) counts as Tailscale while it really goes through it.

The installer asks whether the network you're on is your home network. On a network you haven't answered for, where your local address answers, a notification asks: This is home, or Not here. A home network is known by its Wi-Fi or wired connection and its router together, so after a new router you're asked again. `home-assistant home` shows the networks you've answered for; `home add`, `home not` and `home forget` change the answer for the one you're on.

## From a terminal, and Claude

| Command | What it does |
| --- | --- |
| `home-assistant states` | The devices and their states as JSON; `--search TEXT` only those whose name, area or id has it, `--sensors` adds the sensors |
| `home-assistant set ID STATE` | Puts a device in a state, whatever it is now: `on`/`off`, `open`/`close` (covers), `lock`/`unlock`, `run` (scenes, scripts, buttons) |
| `home-assistant toggle ID` | Switches a device the other way, as Enter in the Launcher does |
| `home-assistant brightness ID PCT` | Sets a light's brightness, 0–100 (0 turns it off) |
| `home-assistant home` | Your home networks, as JSON; `home add` / `home not` / `home forget` for the network you're on |
| `home-assistant scripts [ID]` | The scripts, or one's config as JSON; `automations [ID]` the same for automations |
| `home-assistant script save ID CONFIG` | Creates or replaces a script from its JSON (`automation save` too); `delete ID` removes one |
| `home-assistant call SERVICE [--data JSON]` | Calls any service, such as `vacuum.send_command` |
| `home-assistant history ID [--from WHEN] [--to WHEN] [--period day]` | An entity's changes, or with `--period` (`5minute`, `hour`, `day`, `week`, `month`) its statistics; WHEN is `today`, `yesterday`, a date or a date and time |

Claude (Settings › Claude › Access › Home Assistant) can read the states, and switch a device only after you allow it
on Nightdrive's confirmation card. The card shows the device's name and room from Home Assistant beside its id, and
the new state. It dims a dimmable light on the card too (its brightness now and the new one), with Undo back to what
it was.

It reads the past too ("how much electricity did we use yesterday", "when was the front door opened"): an entity's
changes from Home Assistant's history, which it keeps about 10 days, or a meter's or a temperature's statistics by the
hour, day, week or month, kept for good.

Claude also writes scripts and automations ("a script that vacuums the rooms one at a time"): the card shows what one
does (and when an automation runs) before it is saved, and Undo puts back the one before, or removes the new one. It
reads, saves and deletes those in Home Assistant's own `scripts.yaml` and `automations.yaml` (what its editor makes),
so the token must be an admin's. For what the ready-made actions don't do (a vacuum's room, a thermostat's
temperature), it calls any service, on the card each time.

Unless you turn them on in Access › Home Assistant › (they are on only on the Open level), Claude may not:

- unlock a lock, open a cover (a door, a gate, blinds) or disarm an alarm: it only locks, closes and arms, and runs or writes no scene, script or automation that would, also through a scene or script it starts (it reads what they do from Home Assistant, and doesn't run one it can't read: one made in YAML outside the UI's files or from a blueprint),
- turn an automation on or off, or change or delete one: it can run one and make new ones, but not stop one that guards (a leak alarm),
- read presence, occupancy or motion sensors (or their history, or when an alarm was armed and disarmed), read or switch an `input_boolean` that says whether anyone is home (`someone_home`, `away_mode`), or see where your phones are (the companion app's location, distance, Wi-Fi and activity sensors).

These hold for Claude's calls only: the Launcher, the Home menu and `home-assistant` in a terminal do as before. A door
Home Assistant has as a `switch` is a switch to it, and so is a script that turns that switch on: the card warns when
one's name says a door, gate or lock, but keep such a relay out of Claude's reach in Home Assistant itself.

## Signals

- **A rule's entity:** an entity a rule names passes on the [signal bus](../../docs/signals.md) as the state `home_assistant.state` (`entity`, `state`, `old`, `name`).
- **Examples:** "when the doorbell rings, alarm me" is `nightdrive rules add home_assistant.state --if 'entity eq binary_sensor.doorbell' --if 'state eq on' --alarm 'Doorbell'`, and "when I unlock the computer while the front door is open" a `--while 'home_assistant.state@binary_sensor.front_door state eq on'`.
- **Only those entities:** a rule must name its entity (`eq`, or `in` a list), and one that doesn't gets nothing, so a home's thousands of changes an hour stay in Home Assistant. `home-assistant states --sensors` lists the ids.
- **When values come:** a while's entity has its value from the start, an `on`'s from its first change.
- **One connection:** one service keeps a single connection to Home Assistant while any rule names one (`nightdrive-home-assistant-signals.service`), and none while no rule does.
- **Presence:** Claude sees a person's, a phone's or a presence sensor's state on the bus only with Access › Home Assistant › Presence.
- **An admin's token:** Home Assistant lets only an admin's token follow the changes. With an ordinary user's, a notification says the rules on devices don't run.
- **With the computer off:** a rule marked for the Hub follows its entity from the Hub's machine, with an ordinary user's token ([Rules on the Hub](../../docs/hub.md#rules-on-the-hub)).

Homepage: https://www.home-assistant.io
Needs: a Home Assistant server

# Home

Your home's rooms and lights from Home Assistant in a window of their own, and only those you choose: no list of every entity Home Assistant has, just the rooms you use and the lights in them, live as they change.

## Using it

| Keys | |
| --- | --- |
| Hyper H | Open Home |
| `?` | Home's keys |
| ↑ ↓ or `j` `k` | The room, or the light, above or below (`gg` `G` Home End: first, last); `1`–`9` the room by its place in the sidebar |
| → `l` or `Enter` | From the rooms to the room's lights, where `h` or Esc come back |
| `Enter` or Space | On a light: turn it on or off |
| ← → | On a light: dim or brighten it, 10 % a step (⇧← ⇧→ its lowest or full brightness) |
| `a` | All the room's lights off, or on when all are off |
| `n` or ⌘N | Add a light to the room from Home Assistant: type to find it |
| ⌘⇧N | New room |
| `r` | Rename the room, or the light (its name in Home only; empty gives back Home Assistant's) |
| `d` | Remove the room from Home, or take the light out of the room (⌘Z puts it back) |
| ⌘↑ ⌘↓ | Move the light up or down the room |
| ⌘B | Show or hide the rooms |

- The first time it opens, Home makes your rooms from Home Assistant's areas, each with its lights (a light with no area goes to the room its name begins with). From then on the rooms are yours: a light added in Home Assistant later comes into Home only when you add it.
- A click on a light's bulb or name turns it on or off; its slider, or the wheel over it, sets its brightness. A group (a Hue room or zone, a light group) shows the average of its lights that are on. The rooms' numbers say how many of their lights are on.
- A light Home Assistant can't reach shows as Unavailable, and one it no longer has as Not in Home Assistant: take that one out with `d`.
- Your rooms are in the shared settings (`home.json`), so `nightdrive sync` gives every computer the same ones. Removing Home leaves them there, for when it comes back.

## Setting up

Home talks to Home Assistant through the [Home Assistant](../home-assistant/README.md) plugin, with its addresses and token: installing Home installs that plugin first if it isn't set up. An ordinary user's token is enough.

## In a terminal

| Command | What it does |
| --- | --- |
| `nighthome rooms` | The rooms and their lights, as JSON |
| `nighthome lights` | Every light Home Assistant has, with its area, as JSON |
| `nighthome on ID…`, `off ID…` | Turn lights on or off |
| `nighthome bright PCT ID…` | Set their brightness, 0–100 |
| `nighthome room add NAME` | A new room (`rename`, `remove` and `move` change one: `nighthome room` says how) |
| `nighthome light add ROOM ID` | A light into a room (`remove`, `rename` and `move` too) |

Needs: the Home Assistant plugin, set up
Keys: Hyper H

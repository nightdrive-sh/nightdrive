# Lan Mouse

One mouse and keyboard for this computer and another one beside it, a Mac, Windows or Linux computer: push the pointer past the screen's edge and it carries on on the other computer, with the keyboard along. It is [Lan Mouse](https://github.com/feschber/lan-mouse), with a top bar menu, a watchdog that brings it back when the desktop portal fails, and a choice of when it starts.

![Lan Mouse's menu in the top bar: the switch, the Mac on the right in use now, and Start at work](lan-mouse.jpg)

## Setting it up

- Install Lan Mouse on the other computer too, the same build: this plugin installs `main-69958c6` (a Mac with an older 0.11.0 drops the connection). Its downloads are on [Lan Mouse's releases](https://github.com/feschber/lan-mouse/releases).
- Open Lan Mouse (the launcher, or Open Lan Mouse… in the menu) and add the other computer: its name or address, and the side of the screen it is on. Add this computer on the other one the same way, on the opposite side.
- The first connection asks each side to trust the other's fingerprint: both windows show it.
- The window may be closed: sharing goes on until the menu's switch turns it off.
- Moved the other computer to the other side? Change its side in Lan Mouse's window here and this computer's side on the other one.

## Stuck on the other computer

- The left ⌃ ⇧ ⌘ ⌥ pressed together on this computer's keyboard bring the pointer and keyboard back (Lan Mouse's release keys, `release_bind` in its config; the menu shows them).
- A Mac keeps the edges of every display it has had since Lan Mouse started there: after unplugging one, the pointer may not come back over the side where it was. Quit Lan Mouse on the Mac and open it again after plugging in or unplugging a display.

## In the top bar

- The mouse is dimmed while sharing is off and lit while the pointer is on the other computer. A click opens its menu; a right click turns sharing on or off.
- The menu lists the computers, which side each is on, and when the pointer last crossed. A click on one turns it off or on until Lan Mouse restarts.
- Start: manually, at login, or at a location you made with `nightdrive places add` (its Wi-Fi). At a location it starts on getting there and at login there, and stops when the computer leaves (your phone out for lunch doesn't count): two rules in Launcher › Tools › Rules, which the menu takes away again when you pick another.

## What the plugin looks after

- A modifier held while crossing (⌘, ⇧, Hyper) stays on this computer: the other one doesn't get it, and coming back Lan Mouse lets go there of every key still held. If keys stop reaching the other computer while the mouse still does (a keyboard woke up or was plugged in meanwhile), cross back and over again.
- The watchdog restarts Lan Mouse when its capture is stuck on the other computer or has stopped (a crashed desktop portal), with a notification you can mute (signals `lan-mouse.restarted` and `lan-mouse.gave_up`).
- The Hyprland portal gets room for more open files: it keeps one for every capture Lan Mouse opened, and ran out within a day.

## In a terminal

| Command | What it does |
| --- | --- |
| `lanmouse status` | Running or not, the computers, where the pointer is (`--json`) |
| `lanmouse start`, `lanmouse stop` | Sharing on or off |
| `lanmouse start-at manual` | Start: manually (`login`, or a location's name) |
| `lanmouse window` | Lan Mouse's own window |
| `lan-mouse cli list` | Lan Mouse's own command line |

Claude can tell whether it's on and where the pointer is, and turn it on or off (Settings › Claude › Access › Lan Mouse).

Lan Mouse's own settings are in `~/.config/lan-mouse/config.toml`. It listens on UDP port 4242, which Fedora Workstation's firewall lets through.

Homepage: https://github.com/feschber/lan-mouse
Needs: the other computer on the same network, running the same Lan Mouse build

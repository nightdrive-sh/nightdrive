# Lan Mouse

One mouse and keyboard for this computer and another one beside it, a Mac, Windows or Linux computer: push the pointer past the screen's edge and it carries on on the other computer, with the keyboard along. It is [Lan Mouse](https://github.com/feschber/lan-mouse), with a top bar menu, a watchdog that brings it back when the desktop portal fails, and a choice of when it starts.

![Lan Mouse's menu in the top bar: the switch, the Mac on the right in use now, and Start at work](lan-mouse.jpg)

## Setting it up

- Install Lan Mouse on the other computer too, the same build: this plugin installs `main-69958c6` (a Mac with an older 0.11.0 drops the connection). Its downloads are on [Lan Mouse's releases](https://github.com/feschber/lan-mouse/releases).
- Open Lan Mouse (the launcher, or Open Lan Mouse… in the menu) and add the other computer: its name or address, and the side of the screen it is on. Add this computer on the other one the same way, on the opposite side.
- The first connection asks each side to trust the other's fingerprint: both windows show it.
- The window may be closed: sharing goes on until the menu's switch turns it off.

## In the top bar

- The mouse is dimmed while sharing is off and lit while the pointer is on the other computer. A click opens its menu; a right click turns sharing on or off.
- The menu lists the computers, which side each is on, and when the pointer last crossed. A click on one turns it off or on until Lan Mouse restarts.
- Start: manually, at login, or at a place you made with `nightdrive places add` (its Wi-Fi). At a place it starts on getting there and at login there, and stops on leaving: two rules in Launcher › Tools › Rules, which the menu takes away again when you pick another.
- Lost the mouse to the other side? The switch (or `lanmouse stop` in a terminal) brings it back.

## What the plugin looks after

- A modifier held while crossing (⌘, ⇧, ⌥, Ctrl or Hyper) is let go of on the other computer as the pointer gets there, so a click there isn't a ⌘-click. It presses and lets go of them in pairs that do nothing on a Mac, Windows or Linux (never Super or Alt alone, which would open a menu there), through a virtual keyboard: the installer lets the user at the screen use `/dev/uinput` for it.
- The watchdog restarts Lan Mouse when its capture is stuck on the other computer or has stopped (a crashed desktop portal), with a notification you can mute (signals `lan-mouse.restarted` and `lan-mouse.gave_up`).
- The Hyprland portal gets room for more open files: it keeps one for every capture Lan Mouse opened, and ran out within a day.

## In a terminal

| Command | What it does |
| --- | --- |
| `lanmouse status` | Running or not, the computers, where the pointer is (`--json`) |
| `lanmouse start`, `lanmouse stop` | Sharing on or off |
| `lanmouse start-at manual` | Start: manually (`login`, or a place's name) |
| `lanmouse window` | Lan Mouse's own window |
| `lan-mouse cli list` | Lan Mouse's own command line |

Claude can tell whether it's on and where the pointer is, and turn it on or off (Settings › Claude › Access › Lan Mouse).

Lan Mouse's own settings are in `~/.config/lan-mouse/config.toml`. It listens on UDP port 4242, which Fedora Workstation's firewall lets through.

Homepage: https://github.com/feschber/lan-mouse
Needs: the other computer on the same network, running the same Lan Mouse build

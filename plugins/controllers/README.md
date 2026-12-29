# Controllers

Your Launchkey MK3's knobs, pads and buttons work the desktop while Studio is closed: a knob turns the volume, a pad shows
a Claude run in colour, Play plays Deck. Open Studio and it has the keyboard at once; close it and the desktop has it back.

An Xbox controller works the desktop from the couch while no game runs: the Launcher, windows, Deck and the volume. Start a
game and it has the controller; quit it and the desktop has it back.

A preview. Controllers in the Launcher (or `controllers`) opens its window: the device drawn as it is, with what each control
does on it, the pads in their lights and the knobs where their levels are.

![Controllers: a Launchkey MK3 drawn with what each knob and pad does, and the actions for the picked knob at the right](controllers.jpg)

## What it does to start with

- Knobs 1–4: the system's volume, Deck's, a call's (the app that uses the microphone), and the built-in display's brightness.
- Pads 1–6 (the upper row): your Claude runs, each on its own pad until it ends. Purple works, pulsing orange asks you, orange has stopped, green is ready. A press opens it.
- Track ◀ ▶ and Play: Deck's previous, next, and play or pause.
- The keys do nothing here, and nothing reads them.

The Xbox controller's:

| Control | |
| --- | --- |
| Xbox button | [Games](../games/README.md): there LB and RB change the view, X opens a game's page, and Y is Game Mode |
| Xbox button held | Steam's [Big Picture](../games/README.md#big-picture) |
| Left stick, A, B | Move in lists, open (Enter), back (Esc), in any window |
| Right stick | Scroll, gliding on as a touchpad does. Sideways never goes back or forward |
| LB, RB | Previous, next window of the workspace |
| LT, RT | Previous, next workspace |
| D-pad ▲ ▼, ◀ ▶ | Volume, Deck's previous and next |
| X, Y | Deck: play or pause, like |
| View | The Launcher, open or closed |

The Xbox button's two actions are the same as in Settings › System › Game controller. In a game and in Big Picture holding it always
goes back to the desktop. Menu and Share are free. For the d-pad to move in lists, give its buttons Move up, Move down and so on.

A knob never makes a level jump: turned up, the level rises from where it is, and meets the knob at the end.

## Your own actions

Pick a control on the drawing and an action for it at the right: ⏎ goes to the search there, so ⏎, `study`, ⏎ gives a knob the
study's light. The knob dims it at once.

| Keys | Action |
| --- | --- |
| ← ↓ ↑ → `h` `j` `k` `l` | From control to control |
| ⏎ `/` | Its actions: type to search, ↑ ↓ and ⏎ pick, Esc goes back |
| `d` | No action |
| ⌘Z | Undo |
| Tab | The devices, and back |
| ⌘R | Read the levels and Home Assistant's lights again |
| `?` | The keys |

"As it came" in the list takes a control back to the action it had. A touch on the device shows on the drawing too.

Or tell [Claude](../../docs/claude.md): "the Launchkey's first knob dims the study's light", "pad 8 runs the scene Evening", "what do
the Xbox buttons do?", "when I press pad 9, take a screenshot" (a rule, on its [signal](#signals)).

- Its change shows as a notification with Undo, and Settings › Claude › Access › Controllers says whether it may. What is Home Assistant's it asks you first, every time, and also before it gives a button back an Enter you took from it.
- It checks the light or the scene in Home Assistant first. What would open a door or a lock it gives no control, nor anything of Home Assistant when that is No in Access.

The same from a terminal:

| Command | What it does |
| --- | --- |
| `controllers`, `controllers open pad5` | The window, with that control picked |
| `controllers status` | Whether each controller is connected, and who has it |
| `controllers list`, `list xbox` | The controls, their actions and signals |
| `controllers actions` | The actions there are |
| `controllers set knob6 ha.dim:light.study` | Gives a control an action; `none` for none |
| `controllers set xbox up key.up` | The same for a control two devices have |
| `controllers reset knob6` | The action it came with |
| `controllers disable`, `enable` | The service off or on |
| `controllers uninstall`, `install` | Out of your apps with its service, or back; your actions stay |

- `ha.dim:light.…` on a knob dims a Home Assistant light; `ha.toggle:…` on a pad turns a light, switch, fan or helper on and off, and the pad has the light's colour; `ha.run:…` runs a scene or a script. They need the [Home Assistant](../home-assistant/README.md) plugin.
- Locks and covers can't be picked: a bumped pad shouldn't open a door.
- A change counts within a second, and goes to your other computers with [`nightdrive sync`](../../docs/sync.md).

## Signals

Every control sends one too, with an action or without, so a [rule](../../docs/signals.md) can do anything with it:

    nightdrive signals watch 'launchkey.*'    # see them as you press
    nightdrive rules add launchkey.pad.9 --run 'nightdrive screenshot full'

The Xbox controller's are `xbox.a`, `xbox.lb`, `xbox.menu` …, and a stick's has its `direction` (`xbox.ls`).

A knob sends once it comes to rest (`launchkey.knob.1`, its `value` 0–100), a pad and a button as they go down
(`launchkey.pad.5`, `launchkey.play`). While Studio has the keyboard, or a game the controller, none are sent.

## Good to know

- If another music program needs the Launchkey's DAW mode, `controllers disable` first: only Studio is known to it.
- A game is one in Games, any of Steam's, one in Gamescope, or Steam's Big Picture. While one runs the controller is the game's, also when another window is in front. If a game isn't known, add it to your apps with the category Game.
- While the desktop has the Xbox controller, no other program gets its buttons, Steam in the background neither.
- On a locked screen only the volume, Deck and Home Assistant's actions work.
- A PlayStation controller isn't known here yet: its home button opens [Games](../games/README.md), and Big Picture when held, or what Settings has for the Xbox button; an action only Controllers has isn't done there.
- A device is a file in `devices/`: its controls, what they send and their places on the drawing.
- **Where you were:** after a restart, an update or a crash Controllers opens on the same device and control. Closed by you it opens on the same device.

Needs: a Novation Launchkey MK3 (25, 37, 49, 61 or 88), or an Xbox controller over [Bluetooth](../../docs/top-bar.md#bluetooth) or a cable

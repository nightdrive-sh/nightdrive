# Controllers

Your Launchkey MK3's knobs, pads and buttons work the desktop while Studio is closed: a knob turns the volume, a pad shows
a Claude run in colour, Play plays Deck. Open Studio and it has the keyboard at once; close it and the desktop has it back.

A preview. Controllers in the Launcher (or `controllers`) opens its window: the device drawn as it is, with what each control
does on it, the pads in their lights and the knobs where their levels are.

## What it does to start with

- Knobs 1–4: the system's volume, Deck's, a call's (the app that uses the microphone), and the built-in display's brightness.
- Pads 1–6 (the upper row): your Claude runs, each on its own pad until it ends. Purple works, pulsing orange asks you, orange has stopped, green is ready. A press opens it.
- Track ◀ ▶ and Play: Deck's previous, next, and play or pause.
- The keys do nothing here, and nothing reads them.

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

The same from a terminal:

| Command | What it does |
| --- | --- |
| `controllers`, `controllers open pad5` | The window, with that control picked |
| `controllers status` | Whether the controller is plugged in, and who has it |
| `controllers list` | Its controls, their actions and signals |
| `controllers actions` | The actions there are |
| `controllers set knob6 ha.dim:light.study` | Gives a control an action; `none` for none |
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

A knob sends once it comes to rest (`launchkey.knob.1`, its `value` 0–100), a pad and a button as they go down
(`launchkey.pad.5`, `launchkey.play`). While Studio has the keyboard none are sent.

## Good to know

- If another music program needs the Launchkey's DAW mode, `controllers disable` first: only Studio is known to it.
- A device is a file in `devices/`: its controls, their MIDI and their places on the drawing.

Needs: a Novation Launchkey MK3 (25, 37, 49, 61 or 88)

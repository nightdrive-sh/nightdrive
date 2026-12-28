# The top bar

Click an icon and its menu opens under it. ⌘⇧Space walks through the menus with the arrow keys (or `h` `j` `k` `l`), and ⌘+drag moves an icon.
Launcher › Settings › Top bar has the bar's look and which icons it shows.

On a narrow screen the icons that don't fit go into a **…** menu, the ones farthest from the clock first. If that isn't
enough, the logo and then the empty workspaces make room.

| Menu | What it has |
|---|---|
| **Wi-Fi**, Ethernet | the networks, and your wired profiles; **Reset Wi-Fi** when the chip stops answering ([below](#no-internet)) |
| **Bluetooth** | your devices ([below](#bluetooth)) |
| **Display** | brightness, night light, scale and refresh rate; Arrange displays is in Settings ([below](#displays)) |
| **Battery** | time left, the battery's health and Low Power Mode ([below](#battery)) |
| **System** | load, memory, temperatures and the heaviest processes |
| **Date and time** | a month's calendar with week numbers; with Calendar, today's events |
| **Tailscale** | your devices, and on or off |
| **Sound** | volume and the output, the microphone's volume and which one |
| **Headphones** | while Bluetooth headphones are connected: their battery (AirPods per pod and case), an EQ preset made for them, noise cancelling, and music or headset mode |
| **Microphone**, **Camera** | only while an app uses them: which apps |
| **Red dot and a time** | only while [the screen is recorded](desktop.md#screen-recording) (⌘⌥R): a click stops it |
| **Notifications** | the ones you've had, and Do Not Disturb ([below](#notifications)) |
| **Music** | what Deck is playing, and the controls |
| **Claude** | your Claude Code sessions and usage limits ([Claude sessions](sessions.md)) |

Plugins add menus of their own.

## Bluetooth

- **The switch** also lifts a block another program or the last session left on the radio (`rfkill`). When Bluetooth
  still doesn't turn on, the menu says why, a hardware switch included.
- **Blueman's tray icon** comes once Bluetooth is on: started before the radio is ready, Blueman would block it.
- **The list keeps its order** while it is open, so a row picked with the keys stays put: paired mice, keyboards and
  controllers first, then sound, then the rest, by name; connecting only changes a row's check. Devices a scan finds
  come below, each new one last. The Bluetooth page of Settings and of the launcher is the same.
- **A device that connects** shows a notification with **Disconnect**, for headphones that join every computer they
  know. It disconnects them from this one and keeps them paired.
- **A keyboard's code** to type shows in the menu, or as a notification while the menu is closed.
- **A controller (Xbox)** remembers one computer. To move it here from another, forget it there, hold its pair button
  until the light flashes fast, and pair it in the menu.
- **pair again** on a controller: it connects but does nothing, as its key wasn't kept (often after moving it from
  another computer). Click it with the controller in pairing mode.

## Displays

**Arrange displays** ([Settings](settings.md#arrange-displays) › Displays, or `nightdrive displays`) shows the screens as tiles. Drag them
where they stand on your desk, the laptop's too with the lid closed, and the pointer crosses where they meet. A drop
applies at once.

Beside the picture are the picked display's resolution, scale and refresh rate. A new resolution or refresh rate asks
to be kept, and goes back in 20 seconds unless you do, so a screen left dark comes back by itself. Each display keeps
its own scale, resolution and place on any port: a TV at home and a display at work can take turns on one HDMI port.
Two displays of one model without distinct serial numbers keep theirs by the port they are plugged into.

- **The main display** (Make main, or `m`) has workspaces 1–9, and shows the notifications, Ask Claude, volume,
  brightness and reminders. Unplugged, the next one takes over.
- **The other screens** have a workspace each: ⌘0 the laptop's, ⌘§ (the key left of 1) a second display's. With the lid
  closed only the displays are used, and ⌘0 is workspace 10 of the main display; opening the lid takes it, windows and
  all, back to the laptop's screen. Without a second display ⌘§ does nothing.
- **A display missing** (unplugged, dark after waking, the lid closed): the others move together so the pointer still
  crosses, and go back to their places when it returns. Arranged while it is missing, that set of displays keeps an
  arrangement of its own.
- **A phone** used as a display can be dragged to Away, out of the pointer's reach.
- **Other displays**: mirroring to a TV ([Screen Mirroring](../plugins/mirroring/README.md)), and an iPad or iPhone as a
  display of its own ([VNC Display](../plugins/vnc-display/README.md)).

Google Cast works from Chromium (⋮ › Cast…). Sharing the screen, for these and for video calls, asks in a window of its
own: the whole screen or one window.

## Battery

**Low Power Mode** is tuned's power-saver profile, and turns the icon yellow. The low battery warning at 10 % offers to
turn it on, and plugging in the charger turns it off. Settings › System › Power has both switches.

**A charger too weak** for what the computer uses: when the battery has drained for half a minute with the charger in,
the icon is a yellow battery with a "!", and the menu says why ("Charger too weak: 30 W in, 45 W used", the watts where the
computer tells them). A battery resting at its charge limit doesn't count. The 10 % and 5 % warnings come
with such a charger in too. For a notification, make a rule on
`battery.charger_weak` ([Signals](signals.md)).

When the battery is low (under 20 % as the laptop goes to sleep, and each minute from 5 %), the open windows are kept. If
it runs out, the next login asks whether to open them again, each on its workspace.

**A mouse, keyboard, headphones** or another wireless device warns at 20 % and again at 10 %, once each until it has
charged. One that tells no percentages (many Logitech mice) warns when it says low and critical;
the Bluetooth menu and its Connected notification too say its battery only then.
`nightdrive rules mute default:device.battery_low` turns the warnings off.

## Notifications

≡ at the right end, or ⌘Esc. A click opens the app, a right click removes one, Clear removes all.

- **Keys**: ↑ ↓ or `j` `k` go from one notification to the next, `h` `l` or Tab pick its buttons, ⏎ presses the one
  picked (or opens the app). Opened with ⌘Esc, it starts on the first one under Needs you.
- **Do Not Disturb** (the switch at the top, F6) hides the popups and their sounds; the list keeps them. It stays on over
  a restart and an update until you turn it off.
- **Stacks**: popups from one app stack up, newest on top, and **+N more** opens the stack. The list stacks them too.
- **Needs you**, in the list: what still waits for an answer.
- **A critical one**, or one that waits for your answer (Claude's permission requests, a Bluetooth pairing to
  confirm), stays on screen until you answer or dismiss it. It gets through Do Not Disturb, without a sound. A low one goes straight to the list, without a popup.
- **Later** (with Tasks on) keeps it as a quick task in Tasks › Quick tasks and closes it. It opens the very mail, task
  or event later. A mail's goes by itself once you reply in its thread. If Tasks can't keep it, the notification stays
  and another says why.
- **A crashed app's** can **Ask Claude** why, or **Copy** a short report to paste into a session.
- **Sounds**: Launcher › Settings › Notifications picks them, turns the desktop's own off and sets how loud they are. A
  mixer's "System Sounds" doesn't change them.

### No internet

When Wi-Fi or a cable is connected but the internet doesn't answer for 10 seconds, a notification says so, and **Back
online** when it comes back. Meanwhile the network icon is orange. A hotel's or café's sign-in page gets a notification of
its own: click it to sign in.

There is none when you turn Wi-Fi off, or right after waking up. It follows NetworkManager's own check, once a minute.
Launcher › Settings › Notifications › Internet connection turns it off.

When the Wi-Fi chip's firmware stops answering (seen on a Mac after moving between access points: no networks found,
and turning Wi-Fi off and on doesn't help), the Wi-Fi menu and Settings › Network › Wi-Fi offer **Reset Wi-Fi**. It starts the
chip's driver again, which asks for your password, instead of a restart. `nightdrive network wifi reset` does the same.

## Sound

Output switching has AirPlay speakers too. One starts at most at 30 % and is forgotten at the next login, as on a Mac. The
headphone jack asks what went in. The EQ presets for headphones are
[EasyEffects'](https://github.com/wwmm/easyeffects).

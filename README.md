# Nightdrive

**A keyboard-driven Hyprland desktop for Fedora, on a PC or an Apple Silicon Mac (Fedora Asahi Remix or Aurora).**
Apps of its own, one launcher for everything, your computer on your phone, your data on a server of your own, and a
synthwave look.

![Nightdrive: Mail, Calendar's week and Tasks side by side, with the top bar and the sessions bar](docs/screenshots/desktop.jpg)

**Hi, I'm [Jari Lehtinen](https://github.com/jarilehtinen).** I've always dreamed of making a desktop of my own. As a web
developer, user interfaces and ease of use are at the core of what I do. So I built the desktop I wanted: windows
managed from the keyboard, one launcher for everything, apps that look and work alike, a top bar that just works, and
all of it within reach from my phone.

> **Work in progress.** Nightdrive is my daily setup, published so others can use it or borrow from it. It's made for a PC
> and an Apple Silicon Mac: used on two MacBook Pros, an M2 Max (Fedora Asahi Remix) and, since December 2026, an M5 Max
> ([Aurora Silicon](docs/mac.md#aurora-fedora-remix), whose support is new), and tested on PCs and in virtual machines.
> Feedback, issues and ideas are very welcome.

## Why Nightdrive?

[Hyprland](https://hypr.land) is a great tiling compositor, but on its own it's a toolkit: no bar, launcher, theme or apps.
Nightdrive puts all of that together into one opinionated desktop.

- **One main key, the Windows key on a PC or Command on a Mac**, written ⌘ here. ⌘C / ⌘V work in every app, including
  the terminal; ⌘Space opens the Launcher.
- **Caps Lock is Hyper, the app key.** Hyper + a letter opens an app or brings it to the front: Hyper B the browser,
  Hyper F Files. You pick the app for any letter.
- **Everything in one.** A bar, menus, a launcher, notifications and apps of its own, in one look and made for the
  keyboard. You rarely need a terminal for everyday things.
- **Fits the machine it's on.** The installer recognises a PC, an Apple Silicon Mac or a virtual machine and sets up the
  keyboard layout, the graphics driver (NVIDIA too) and the display scale to match.

## Highlights

### Your computer on your phone and tablet

Companion brings your tasks, today's events, notes, Inbox, music, dictation and Claude Code sessions to a phone or tablet,
over Tailscale from anywhere ([public beta in TestFlight](https://testflight.apple.com/join/RyMRtfJw); [Companion](docs/companion.md);
[the app's code](https://github.com/nightdrive-sh/nightdrive-companion)).

![Companion on an iPad: the home with your tasks, today's events, music and dictation, and a Claude Code session's question](docs/releases/0.7.0-companion.jpg)

### Your own cloud: the Hub

Tasks, Notes, Inbox, Deck and more stay the same on all your computers and your phone, through a small server of your
own instead of a paid cloud. Every device keeps a full copy and works offline ([Hub](docs/hub.md)).

![The Hub in the middle: a laptop, a desktop, a phone and a tablet send their changes to it, and it passes each one on to the others](docs/screenshots/hub.svg)

### Apps of its own

Files, Mail, Calendar, Contacts, Tasks, Today, Notes, Deck, Reader and more, made for the keyboard and in the desktop's
colours, fitting any window ([Nightdrive's apps](docs/apps.md)).

![Mail, Calendar, Files and Tasks, each in a window of its own](docs/screenshots/apps.jpg)

### A launcher for everything

**⌘Space**, and one search reaches apps, clipboard history, passwords, emoji, settings, keybindings, software to install
and answers like `100 eur in usd` ([The Launcher](docs/launcher.md)).

![The Launcher: Ask Claude, Apps, Clipboard, Sessions, Tools, Keybindings, Settings, System and Power](docs/screenshots/launcher.jpg)

### Screen recording

**⌘⌥R** records a region, a window or a display as an MP4 in your Videos folder, with the microphone, the computer's sound,
both or neither; ⌘⌥R again stops it ([Screen recording](docs/desktop.md#screen-recording)).

### Claude, built in

[Claude Code](https://claude.com/claude-code) is part of the desktop, as far as you let it be: Hyper Space asks Claude
anywhere, the bottom bar shows your sessions, and a task can be handed to Claude. It needs a Claude Pro or Max plan, and
what Claude reads goes to Anthropic ([Claude and your desktop](docs/claude.md)).

![Ask Claude over Files: the three pictures marked there went with the question, and Claude's answer says the mail to Aino with them is in Drafts; the field waits below, and three Claude Code sessions run in the bottom bar](docs/screenshots/ask-claude.jpg)

## Install

A PC, an Apple Silicon Mac or a virtual machine with a minimal Fedora 44 or 45 ([Requirements](docs/requirements.md)). Logged
in on its text console, with a network connection:

```sh
nmcli device wifi connect "Network name" --ask   # on Wi-Fi; a cable needs nothing
curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash
```

It says what it will do and waits for Enter; then reboot. Trying it on the system you already use, the options and the
way back: [Install](docs/install.md).

## Documentation

- **Getting started:** [Requirements](docs/requirements.md) · [Install](docs/install.md) ([PC](docs/pc.md),
  [Mac](docs/mac.md), [virtual machine](docs/vm.md)) · [Updating](docs/updating.md) · [What's included](docs/whats-included.md)
- **The desktop:** [Keyboard shortcuts](docs/keys.md) · [The Launcher](docs/launcher.md) · [Settings](docs/settings.md) · [The top bar](docs/top-bar.md) ·
  [Day to day](docs/desktop.md) · [Dictation](docs/dictation.md) · [Reminders](docs/reminders.md) ·
  [Printing](docs/printing.md) · [Backup](docs/backup.md)
- **Apps and plugins:** [Nightdrive's apps](docs/apps.md) · [Keys in every app](docs/app-keys.md) ·
  [Inbox](docs/inbox.md) · [Thunderbird](docs/thunderbird.md) · [All plugins](plugins)
- **Claude:** [Claude and your desktop](docs/claude.md) · [Claude sessions](docs/sessions.md)
- **Sync and phone:** [Hub](docs/hub.md) · [Settings on several machines](docs/sync.md) · [Companion](docs/companion.md)
- **Make it yours:** [The config files](docs/make-it-yours.md) · [Signals and rules](docs/signals.md) ·
  [Making a plugin](plugins/README.md) · [The nightdrive command](docs/commands.md) · [How it works](docs/how-it-works.md)
- **Contributing:** [Want to participate?](docs/contributing.md) · [The sandbox](docs/sandbox.md) ·
  [Discussions](https://github.com/nightdrive-sh/nightdrive/discussions) · [Issues](https://github.com/nightdrive-sh/nightdrive/issues)
- **Known issues** with a workaround but no fix yet: [Known issues](docs/known-issues.md)

## Credits

Built on [Hyprland](https://hypr.land) and [Quickshell](https://quickshell.org), on top of the [Asahi Linux](https://asahilinux.org) team's work. The colours start
from the [Tokyo Night](https://github.com/enkia/tokyo-night-vscode-theme) palette, and the icons are [Lucide](https://lucide.dev) (ISC).
The wallpapers were made with ChatGPT image generation for now (artists welcome, see [Want to participate?](docs/contributing.md)).

## License

[MIT](LICENSE). The bundled Lucide icon font and icons are ISC-licensed. Forge's printing profiles (`plugins/forge/profiles`) are made from PrusaSlicer's and OrcaSlicer's, and stay under their license, [AGPL-3.0](plugins/forge/profiles/LICENSE).

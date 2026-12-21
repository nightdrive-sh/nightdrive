# Nightdrive

**A keyboard-driven Hyprland desktop for Fedora, on a PC or an Apple Silicon Mac (Fedora Asahi Remix).**
Apps of its own, one launcher for everything, your computer on your phone, your data on a server of your own, and a
synthwave look.

![Nightdrive: Mail, Calendar's week and Tasks side by side, with the top bar and the sessions bar](docs/screenshots/desktop.jpg)

**Hi, I'm [Jari Lehtinen](https://github.com/jarilehtinen).** I've always dreamed of making a desktop of my own. As a web
developer, user interfaces and ease of use are at the core of what I do. So I built the desktop I wanted: windows
managed from the keyboard, one launcher for everything, apps that look and work alike, a top bar that just works, and
all of it within reach from my phone.

> **Work in progress.** Nightdrive is my daily setup, published so others can use it or borrow from it. It's made for a PC
> and an Apple Silicon Mac: used every day on a MacBook Pro 14″ (M2 Max), and tested on PCs and in virtual machines.
> Feedback, issues and ideas are very welcome.

## Why Nightdrive?

[Hyprland](https://hypr.land) is a great tiling compositor, but on its own it's a toolkit: no bar, launcher, theme or apps.
Nightdrive puts all of that together into one opinionated desktop.

- **One main key, the Windows key on a PC or Command on a Mac.** This README writes it ⌘ (the Super key).
  ⌘C / ⌘V / ⌘X work in every app, including the terminal. ⌘S saves, ⌘W closes, ⌘Q quits, ⌘Space opens the Launcher.
- **Caps Lock is Hyper, the app key.** Hyper + a letter opens an app or brings it to the front: Hyper B the browser,
  Hyper F Files, Hyper M music. You pick the app for any letter or digit.
- **Fits the machine it's on.** The installer recognises a PC, an Apple Silicon Mac or a virtual machine and sets up the
  keyboard layout, the graphics driver (NVIDIA too) and the display scale to match.
- **Everything is a keystroke away.** You rarely need a terminal for everyday things.
- **Apps of its own**, made for the keyboard and in the desktop's colours.
- **Simple and readable.** Plain config files, a few small scripts, and comments that explain *why*.

## Highlights

### Your computer on your phone and iPad

Companion brings Nightdrive to an iPhone or iPad, over Tailscale and from anywhere: your tasks and today's events, your
notes and Inbox, what Deck is playing, a button to dictate into the computer, and your Claude Code sessions to answer
from the sofa. It's an iOS app ([public beta in TestFlight](https://testflight.apple.com/join/RyMRtfJw)) or a web app on the home screen; with a [Hub](#your-own-cloud-the-hub),
the app's Tasks, Notes and Inbox work with the computer off ([Companion](docs/companion.md)).

![Companion on an iPad: the home with your tasks, today's events, music and dictation, and a Claude Code session's question](docs/releases/0.7.0-companion.jpg)

### Your own cloud: the Hub

Hub keeps Tasks, Notes, Inbox, Recorder, Deck and the Launcher's snippets the same on all your computers (Tasks, Notes
and Inbox on your phone too), through a small server of your own instead of a paid cloud: a home server, a virtual
machine or one of your computers, over Tailscale. Every device keeps a full copy and works offline; the Hub carries the
changes and keeps every version. `nightdrive hub setup` sets one up ([Hub](docs/hub.md)).

![The Hub in the middle: a laptop, a desktop, a phone and a tablet send their changes to it, and it passes each one on to the others](docs/screenshots/hub.svg)

### Apps of its own

They fit any window: tiled narrower, the sidebar steps aside; narrower still, the list and the message take turns. All
but Reader, Garage, Forge and Home come with every install.

- **[Files](plugins/files/README.md)**: your files and folders, with yazi's keys beside the ⌘ ones and a preview on Space
- **[Mail](plugins/mail/README.md)**: any IMAP account, quiet reading, notifications you can answer from
- **[Calendar](plugins/calendar/README.md)**: iCloud, Google and CalDAV, with reminders and invitations from Mail
- **[Contacts](plugins/contacts/README.md)**: iCloud, Google and CardDAV, in sync both ways
- **[Tasks](plugins/tasks/README.md)**: your tasks, and the work Claude does on them in a session on the task's page
- **[Today](plugins/today/README.md)**: the day's events, tasks, unread mail and waiting Claude sessions in one window
- **[Inbox](plugins/inbox/README.md)**: messages from Claude's sessions and your apps, to look at when you have time
- **[Notes](plugins/notes/README.md)**: your Markdown notes in `~/Notes`, with folders and #tags
- **[Text](plugins/text/README.md)**: plain text files, configs and scripts, side by side
- **[Recorder](plugins/recorder/README.md)**: record from a microphone, and turn it into text
- **[Deck](plugins/deck/README.md)**: Spotify (Premium) with your albums on a shelf
- **[Ferry](plugins/ferry/README.md)**: a mailbox over Tailscale between your computers and your phone
- **[Games](plugins/games/README.md)**: your games with their covers, Steam's too, played with a controller
- **[Viewer](plugins/viewer/README.md)**: PDFs from Files, Mail or a link, with the pages small in a sidebar, search, printing and Save as
- **[Disk Usage](plugins/disk-usage/README.md)**: what takes up the space, and the caches to clean up
- **[Reader](plugins/reader/README.md)** (optional): your feeds as a magazine's front page, articles and books turned a page at a time, magazines' PDFs as spreads
- **[Garage](plugins/garage/README.md)** (optional): virtual machines, with snapshots to go back to
- **[Forge](plugins/forge/README.md)** (optional): 3D printing without a slicer to learn, and your prints in a library
- **[Home](plugins/home/README.md)** (optional): your rooms from Home Assistant, with the lights, scenes, heating, locks and sensors you choose

![Mail, Calendar, Files and Tasks, each in a window of its own](docs/screenshots/apps.jpg)

### A launcher for everything

**⌘Space** opens the Launcher. Start typing, and one search reaches all of it:

- **Apps**, **clipboard history**, **emoji** and **screenshots**
- **Passwords** from 1Password, with usernames and one-time codes
- **Settings** and every **keybinding**
- **Software** from Fedora and Flathub, Nightdrive's optional apps and plugins, and updates
  ([installing](docs/launcher.md#installing-software))
- **Power**: lock, sleep, log out, restart and shut down
- **Answers**: `15% of 80`, `5 km in miles`, `100 eur in usd`

More in [The Launcher](docs/launcher.md).

![The Launcher: Ask Claude, Apps, Clipboard, Sessions, Tools, Keybindings, Settings, System and Power](docs/screenshots/launcher.jpg)

### Claude, built in

[Claude Code](https://claude.com/claude-code) is part of the desktop, as far as you let it be:

- **Ask Claude**: Hyper Space anywhere, or type in the Launcher and press ⌘Enter. Claude does it with Nightdrive's tools:
  finds a mail and drafts the reply, adds a task, plays an album. What's selected in the window is offered to attach.
- **Sessions**: the bottom bar shows every Claude Code session and which one needs you ([Claude sessions](docs/sessions.md)).
- **Tasks' runs**: *Do task* hands a task to a session; its questions and its report wait on the task's page.
- **Claude writes** (⌘⇧C): a rough draft in any app, written out in a tone that fits.
- **Access**: each area (Mail, Files…) is *Allow*, *Ask* or *No*; sending, installing and devices always ask, and
  passwords are never there.

![Ask Claude over Files: the three pictures marked there went with the question, and Claude's answer says the mail to Aino with them is in Drafts; the field waits below](docs/screenshots/ask-claude.jpg)

It needs a Claude Pro or Max plan; the rest of Nightdrive works without one. The tools are experimental, and what Claude
reads goes to Anthropic ([Claude and your desktop](docs/claude.md), [What reaches Anthropic](docs/claude.md#what-reaches-anthropic)).

### Little things that add up

- **[Menus in the top bar](docs/top-bar.md)**: Wi-Fi, Bluetooth, sound, display, battery and the rest, a click away;
  ⌘⇧Space walks them with the arrow keys.
- **[Dictation](docs/dictation.md)**: hold a key, speak, and let go. It runs fully offline.
- **[Reminders](docs/reminders.md)**: in 15 minutes, at 22:45, or when you get to work. Commands can wait the same way.
- **Snippets**: type a trigger anywhere, and it becomes the text ([more](docs/launcher.md#tools)).
- **[Settings sync](docs/sync.md)**: `nightdrive sync` makes your settings the same on all your computers, with a Hub.
- **Closed by mistake?** ⌘⇧U opens the window again, in the same place.
- **Themes**: seven colours that change the whole desktop at once, two synthwave wallpapers and your own.
- **[Web apps](docs/desktop.md#web-apps)**: any site as an app window, with its own icon and notifications.
- **Battery ran out?** The next login offers to open your windows again ([more](docs/top-bar.md#battery)).
- **[Remote login](docs/desktop.md#remote-login)**: SSH over Tailscale and on the networks you allow, off by default.
- **[Signals and rules](docs/signals.md)**: the desktop does something when something happens, as you tell it.

Default apps, games, region, the lock screen and the rest are in [The desktop, day to day](docs/desktop.md).

## What's included

Nightdrive's own apps are [above](#apps-of-its-own). Under and beside them:

| | With | |
|---|---|---|
| Window manager | [Hyprland](https://hypr.land) | Lua config, ⌘ keybindings |
| Bar, menus, Launcher, notifications | [Quickshell](https://quickshell.org) | one themed shell for all of them |
| Terminal | [kitty](https://sw.kovidgoyal.net/kitty/) | or Ghostty, foot, Alacritty or WezTerm ([Default apps](docs/desktop.md#default-apps)) |
| Browser | Firefox | themed, no tab bar with one tab |
| AI | [Claude Code](https://claude.com/claude-code) | needs a paid plan; how far it may go is [yours to set](docs/claude.md) |
| Dictation | [Voxtype](https://github.com/peteonrails/voxtype) with Parakeet | [offline](docs/dictation.md) |
| Network | NetworkManager, BlueZ, [Tailscale](plugins/tailscale/README.md) | |
| Audio | PipeWire, [EasyEffects](https://github.com/wwmm/easyeffects) | AirPlay speakers too |
| Printing | CUPS | [no drivers](docs/printing.md): the printers on the network you're on |
| Backup | restic | [once a day](docs/backup.md), encrypted, to a server, a bucket or a disk |
| Sync | [Hub](docs/hub.md) | Tasks, Notes and more on all your computers, through a small server of your own |
| Phone and iPad | [Companion](docs/companion.md) | your tasks, notes, dictation and Claude sessions, over Tailscale |
| Lock and idle | hypridle and Nightdrive's login screen | [a screensaver](docs/desktop.md#the-screensaver), then the lock |
| Images, Markdown | Loupe, [Apostrophe](https://apps.gnome.org/Apostrophe/) | |
| Fonts | [Inter](https://rsms.me/inter/), [JetBrains Mono](https://www.jetbrains.com/lp/mono/) | |

Optional, in Launcher › System › Install or `nightdrive plugins`: [1Password](plugins/1password/README.md),
[Home Assistant](plugins/home-assistant/README.md), [Mac Keyboard Shortcuts](plugins/keyd/README.md),
[Translate](plugins/translate/README.md), [Logs](plugins/logs/README.md), [Story](plugins/story/README.md), [LocalSend](plugins/localsend/README.md),
[AirPlay Receiver](plugins/airplay-receiver/README.md), [Thunderbird](docs/thunderbird.md), WhatsApp, Slack and
[more](plugins).

## Requirements

One of these, with a minimal Fedora 44:

- A **PC** (x86_64) with NVIDIA, AMD or Intel graphics, and **Fedora 44** from the
  [Everything netinstall image](https://fedoraproject.org/misc/), *Fedora Custom Operating System* picked in its Software
  Selection ([Nightdrive on a PC](docs/pc.md)).
- An **Apple Silicon Mac** (M1 or M2 series) with **[Fedora Asahi Remix](https://asahilinux.org/fedora/) 44 Minimal**
  ([Nightdrive on a Mac](docs/mac.md)).
- A Fedora 44 **virtual machine** on the computer you already have ([In a virtual machine](docs/vm.md)).

The KDE edition of either works too: KDE stays as a fallback session until
[`nightdrive minimal`](docs/install.md#from-fedora-kde-to-minimal) removes it.

Claude's features need a paid Claude plan, Pro or Max. The rest of Nightdrive works without one.

## Install

On a fresh Fedora 44, logged in as your user on its text console, with a network connection:

```sh
nmcli device wifi connect "Network name" --ask   # on Wi-Fi; a cable needs nothing
curl --proto '=https' --tlsv1.2 -fsSL https://nightdrive.sh/install | bash
```

It clones Nightdrive into `~/dotfiles`, says what it is about to do and waits for Enter. Then sudo asks for the password
once and the rest runs unattended: the system update takes a while. If it stops (a lost connection), it says where: run it
again. On a Mac it may first ask for the keyboard layout. At the end, **reboot**.

**Trying it on the system you already use?** Nightdrive removes none of your packages, apps or files. It does change:

- Your settings that it has its own for (`~/.config/hypr`, `kitty`…) are moved to `<name>.bak-<time>`.
- The login screen and the boot splash become Nightdrive's (`--no-greeter` and `--no-splash` keep yours).
- GTK apps get its fonts, icons and colours, in your other desktops too.
- SSH is limited or turned off, and a computer without a firewall gets one.

[What it changes, and the way back](docs/install.md#what-it-changes-and-the-way-back) has the whole list with the command
that undoes each. `--dry-run` shows what it would do, and `--choose` lets you pick the optional parts: they go after `--`,
as in `… | bash -s -- --dry-run` ([all the options](docs/install.md#installer-options), and
[installing by hand](docs/install.md#the-same-by-hand)).

If the login screen doesn't come up, log in on the text console (Ctrl+Alt+F3) and run `start-hyprland`
([more](docs/install.md#the-login-screen)).

### First login

**Welcome to Nightdrive** opens and helps you set up Tailscale, Mail, Contacts, Deck and Ferry: with Claude, a session for
each, or by yourself, a step at a time. Leave what you don't need. Launcher › System › *Set up Nightdrive* opens it again.

With Claude, you also choose how much it may use of your desktop ([Claude and your desktop](docs/claude.md)). 1Password
and Thunderbird need [a step of your own](docs/install.md#what-stays-manual).

### Updating

Nightdrive checks for changes every six hours, and a notification with an **Update** button tells when there are some. You
can also update from the Launcher (**Update**) or a terminal:

```sh
nightdrive update
```

- **Your own edits stay.** A repo with uncommitted changes or commits of its own is skipped, and the end of the update
  says why and what to run. One update runs at a time.
- **Stable** (the `main` branch) gets tested releases, each with notes on what's new ([changelog](CHANGELOG.md)).
  **Development** (`dev`) gets every change first. Launcher › Settings › Update channel switches.
- **A new app** of Nightdrive's comes with an update, once. Remove it, and it stays removed.

#### The nightdrive command

The same command reaches the settings from a terminal. `nightdrive` alone lists everything; these are the most useful:

| Command | What it does |
|---|---|
| `nightdrive update` | Updates Nightdrive and the system |
| `nightdrive version` | The release you have, and the channel |
| `nightdrive restart` | Restarts the top bar, the menus and the notifications |
| `nightdrive theme color teal` | Changes the theme colour |
| `nightdrive wallpaper set IMAGE` | Changes the wallpaper |
| `nightdrive apps install garage` | Installs one of Nightdrive's apps |
| `nightdrive plugins` | The optional parts; `plugins install ID` installs one, `plugins off ID` hides it |
| `nightdrive remind 15 "Tea"` | A reminder in 15 minutes |
| `nightdrive schedule 14:45 "make"` | Runs a command later, once |
| `nightdrive ask "Fix the clock"` | Claude Code in a new terminal, with that as its first message |

The rest are in [The nightdrive command](docs/commands.md).

## Keys

⌘ is the Super key: the Windows key on a PC, Command on a Mac. Hyper is Caps Lock.

| Keys | Action |
|---|---|
| ⌘ Space | Launcher |
| ⌘ Enter | Terminal (in the Launcher with text typed: Ask Claude) |
| Hyper Enter | Terminal in the home folder |
| Hyper Space | [Ask Claude](#claude-built-in) |
| ⌘ ⌃ Enter | Claude Code in a terminal |
| Hyper B / F / E / M / P | Browser / Files / Email / Music / 1Password |
| ⌘ C / ⌘ V / ⌘ X | Copy, paste, cut, in every app |
| ⌘ W / ⌘ Q | Close (background apps are only hidden) / quit |
| ⌘ ⇧ U | Open the closed window again |
| ⌘ arrows / ⌘ ⇧ arrows | Go to the window that way / move the window |
| ⌘ ⇧ F / ⌘ ⇧ T | Fullscreen / tile or float the window |
| ⌘ ⌥ − / ⌘ ⌥ + | The window narrower / wider |
| ⌘ ⇧ G | Window tabs: make the window a group, or break it up |
| ⌥ Tab | The app's next window |
| ⌘ 1…0 / ⌘ ⇧ 1…0 | Go to a workspace / move the window there |
| ⌘ D / ⌘ ⇧ D | The drawer / put the window in it, or take it back out |
| ⌘ ⇧ V / ⌘ ⇧ E | Clipboard history / emoji |
| ⌘ ⇧ C | [Claude writes](docs/claude.md#claude-writes) |
| ⌘ ⇧ S | Screenshot to the clipboard: drag a region, click a window, right-click for the whole display (⌘ ⌥ S / ⌘ ⌥ ⇧ S: straight to a window / every display) |
| ⌘ ⌃ S | [The text in a region](docs/desktop.md#text-in-a-picture) to the clipboard |
| ⌘ Esc | Notifications |
| F5 / Fn / Insert | [Dictation](docs/dictation.md), held: F5 or Fn on a Mac, Insert on a PC |
| ⌘ ⌃ L | Lock |
| ⌘ ⇧ K | All shortcuts |

The full list is in [`config/hypr/SHORTCUTS.md`](config/hypr/SHORTCUTS.md).

### Keys in every app

Nightdrive's own apps share their keys: `j` `k` move, `l` opens and `h` goes back, `/` searches, `s` selects, `n` `r` `d`
make, rename and delete, and `?` shows the app's own. [The whole list, and the exceptions](docs/app-keys.md).

## Make it yours

- **Settings** are in the Launcher (⌘Space › Settings): the theme, the bars, displays, default apps and which app each
  Hyper key opens. The theme and the top bar are kept in `~/.config/nightdrive/settings/`, a JSON file each, the home
  every shared setting moves to ([where settings are kept](docs/make-it-yours.md#where-settings-are-kept)).
  `nightdrive sync` makes them the same on every computer joined to your [Hub](docs/hub.md), and installs the
  programs you installed on another (Settings › Hub › Sync settings; [Settings on several machines](docs/sync.md)).
- **This machine's own** go to `config/hypr/local.lua`, which git ignores: overrides for Hyprland, the display scale, the
  keyboard layout.
- **Keybindings** are in [`config/hypr/bindings.lua`](config/hypr/bindings.lua).
- **Plugins**: a top bar menu, keys or a service of your own is a folder; [`plugins/README.md`](plugins/README.md) has an
  example to copy. `nightdrive plugins add <git-url>` adds someone else's.
- **Private additions**, like work tools, go in git-ignored *local* slots, linked from a repo of your own.

The files, the slots and X11 apps' scale are in [Make it yours: the config files](docs/make-it-yours.md).

## How it fits together

Quickshell draws the top bar, its menus and the Launcher, which use ordinary command-line tools such as `wpctl`, `nmcli`
and `dnf`. Hyprland's config is Lua, and one script derives every shade of the theme from one colour. The config is linked
from `~/dotfiles` into `~/.config`, so an edit shows as you save it. More in [How it works](docs/how-it-works.md).

## Good to know

- **Known issues** with a workaround but no fix yet are in [docs/known-issues.md](docs/known-issues.md).
- **Hyprland and Quickshell come from Nightdrive's own COPR**, as Fedora has no Hyprland
  ([which packages](docs/how-it-works.md#where-the-packages-come-from)).
- **No credentials are stored in this repo.** Tokens stay with each app or in 1Password.

## Want to participate?

Nightdrive is work in progress, and help of almost any kind moves it forward:

- **Try it on your machine.** It's used daily on a MacBook Pro 14″ (M2 Max) and tested on a PC and in virtual machines.
  A report from your PC (NVIDIA, AMD or Intel graphics) or Apple Silicon Mac is valuable (in Discussions), whether
  everything worked or something broke.
- **Ask or share in [Discussions](https://github.com/nightdrive-sh/nightdrive/discussions):** questions, ideas, how it runs
  on your machine, or a screenshot of your setup.
- **Open an [issue](https://github.com/nightdrive-sh/nightdrive/issues)** for a bug or a rough edge. A screenshot or the output
  of the failing command helps a lot.
- **Send a pull request.** Keep it small and in the spirit of the rest: plain files, comments that explain *why*, and nothing
  personal (that goes in the git-ignored local slots, see [Make it yours](#make-it-yours)). [`AGENTS.md`](AGENTS.md) has the
  working notes, handy for people and coding agents alike. Not running Nightdrive yourself? `nightdrive sandbox` runs the
  desktop in a headless container on Linux with Podman and a GPU, for checks and screenshots ([docs/sandbox.md](docs/sandbox.md)).
- **Wallpaper artists welcome.** There's only so much time, and wallpapers are where I'd most love a hand. The ones in Nightdrive
  were made with ChatGPT image generation for now, and I'd much rather ship art by real artists. If you make synthwave
  art, or know someone who does, and would like to see it on Nightdrive desktops, say hello in
  [Discussions](https://github.com/nightdrive-sh/nightdrive/discussions).

## Credits

Inspired by [Omarchy](https://omarchy.org). Built on [Hyprland](https://hypr.land) and [Quickshell](https://quickshell.org), on top of the [Asahi Linux](https://asahilinux.org) team's work. The colours start
from the [Tokyo Night](https://github.com/enkia/tokyo-night-vscode-theme) palette, and the icons are [Lucide](https://lucide.dev) (ISC).
The wallpapers were made with ChatGPT image generation for now (artists welcome, see [Want to participate?](#want-to-participate)).

## License

[MIT](LICENSE). The bundled Lucide icon font and icons are ISC-licensed. Forge's printing profiles (`plugins/forge/profiles`) are made from PrusaSlicer's and OrcaSlicer's, and stay under their license, [AGPL-3.0](plugins/forge/profiles/LICENSE).

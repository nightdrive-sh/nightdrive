# What's included

Nightdrive's own apps are in [Nightdrive's apps](apps.md). Under and beside them:

| | With | |
|---|---|---|
| Window manager | [Hyprland](https://hypr.land) | Lua config, ⌘ keybindings |
| Bar, menus, Launcher, notifications | [Quickshell](https://quickshell.org) | one themed shell for all of them |
| Terminal | [kitty](https://sw.kovidgoyal.net/kitty/) | or Ghostty, foot, Alacritty or WezTerm ([Default apps](desktop.md#default-apps)) |
| Browser | Firefox | themed, no tab bar with one tab |
| AI | [Claude Code](https://claude.com/claude-code) | needs a paid plan; how far it may go is [yours to set](claude.md) |
| Dictation | [Voxtype](https://github.com/peteonrails/voxtype) with Parakeet | [offline](dictation.md) |
| Network | NetworkManager, BlueZ, [Tailscale](../plugins/tailscale/README.md) | |
| Audio | PipeWire, [EasyEffects](https://github.com/wwmm/easyeffects) | AirPlay speakers too |
| Printing | CUPS | [no drivers](printing.md): the printers on the network you're on |
| Backup | restic | [once a day](backup.md), encrypted, to a server, a bucket or a disk |
| Sync | [Hub](hub.md) | Tasks, Notes and more on all your computers, through a small server of your own |
| Phone and tablet | [Companion](companion.md) | your tasks, notes, dictation and Claude sessions, over Tailscale |
| Lock and idle | hypridle and Nightdrive's login screen | [a screensaver](desktop.md#the-screensaver), then the lock |
| Images, Markdown | Loupe, [Apostrophe](https://apps.gnome.org/Apostrophe/) | |
| Fonts | [Inter](https://rsms.me/inter/), [JetBrains Mono](https://www.jetbrains.com/lp/mono/) | |

Optional, in Launcher › System › Install or `nightdrive plugins`: [1Password](../plugins/1password/README.md),
[Home Assistant](../plugins/home-assistant/README.md), [Mac Keyboard Shortcuts](../plugins/keyd/README.md),
[Translate](../plugins/translate/README.md), [Logs](../plugins/logs/README.md), [Story](../plugins/story/README.md), [LocalSend](../plugins/localsend/README.md),
[AirPlay Receiver](../plugins/airplay-receiver/README.md), [Thunderbird](thunderbird.md), WhatsApp, Slack and
[more](../plugins).

## Little things that add up

- **[Menus in the top bar](top-bar.md)**: Wi-Fi, Bluetooth, sound, display, battery and the rest, a click away;
  ⌘⇧Space walks them with the arrow keys.
- **[Dictation](dictation.md)**: hold a key, speak, and let go. It runs fully offline.
- **[Reminders](reminders.md)**: in 15 minutes, at 22:45, or when you get to work. Commands can wait the same way.
- **Snippets**: type a trigger anywhere, and it becomes the text ([more](launcher.md#tools)).
- **[Settings sync](sync.md)**: `nightdrive sync` makes your settings the same on all your computers, with a Hub.
- **Closed by mistake?** ⌘⇧U opens the window again, in the same place.
- **Themes**: seven colours that change the whole desktop at once, two synthwave wallpapers and your own.
- **[Web apps](desktop.md#web-apps)**: any site as an app window, with its own icon and notifications.
- **Battery ran out?** The next login offers to open your windows again ([more](top-bar.md#battery)).
- **[Remote login](desktop.md#remote-login)**: SSH over Tailscale and on the networks you allow, off by default.
- **[Signals and rules](signals.md)**: the desktop does something when something happens, as you tell it.

Default apps, games, region, the lock screen and the rest are in [The desktop, day to day](desktop.md).

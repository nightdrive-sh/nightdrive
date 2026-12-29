# Make it yours: the config files

Most choices are in Launcher › Settings (⌘Space › Settings): the theme, the bars, displays, default apps and which app
each Hyper key opens. The theme and the top bar are kept in `~/.config/nightdrive/settings/`, a JSON file each
([where settings are kept](#where-settings-are-kept)). `nightdrive sync` makes them the same on every computer joined to
your [Hub](hub.md), and installs the programs you installed on another (Settings › Hub › Sync settings;
[Settings on several machines](sync.md)).

This page is for the rest: the files to edit, and where your own additions go so that an update doesn't touch them.

## This machine's settings

`config/hypr/local.lua` is this machine's own file, which git ignores. The installer writes the display scale and the
keyboard layout there, and the login screen uses the layout too. Your own Hyprland overrides go there as well.

- **Scale and refresh rate** picked in Launcher › Settings › Display win over it. The defaults at the top of
  [`config/hypr/hyprland.lua`](../config/hypr/hyprland.lua) are a MacBook's (scale 2, Finnish Mac keyboard).
- **HDR** stays off: a fullscreen HDR video doesn't switch the screen to HDR, as that washed out the colours on screens
  and drivers without it. Where HDR works, `hl.config({ render = { cm_auto_hdr = 1 } })` turns it on.

### X11 apps

X11 apps (REAPER, Steam, Discord) draw at the screen's full resolution, so they are sharp but small on a scaled screen.
Turn up the app's own scale or zoom in its settings.

In Steam it is the UI scale slider in Steam › Settings › Accessibility: 200% matches a display at scale 2.

## Where settings are kept

The settings you'd want the same on every machine get one home, `~/.config/nightdrive/settings/`, a JSON file per area,
which `nightdrive sync` carries between your machines ([Settings on several machines](sync.md)). Among them:

- `theme.json`: `color`, `look` (only what differs from the Default theme) and `name` (the theme picked or saved)
- `bar.json`: `opacity`, `icons`, `highlight`, `icon_opacity`, and the modules' `hidden` and `order`
- `app-keys.json` (Hyper keys), `apps.json` (the launcher's), `notifications.json` (with the sounds), `idle.json`,
  `clock.json`, `region.json`, `launcher.json`, `autostart.json` (the startup apps), `home.json`, `plugins.json` (those
  turned off), `themes/` and `claude/write.txt`

A machine can keep its own value of any key: `nightdrive settings override bar opacity=60` (see [This machine's own
values](sync.md#this-machines-own-values)).

`nightdrive settings get bar` prints one, `nightdrive settings set bar opacity=80` changes a key (`opacity=` unsets it).
That only writes the file, which shows at the next login: `nightdrive theme` and `nightdrive bar-style` change a setting
and show it at once. A file is written with its keys sorted, so a change is one line. `nightdrive update` moves the
older files (`~/.local/state/theme-color`, `bar-opacity`, `nightdrive/app-keys` …) in, and the programs move them
themselves when they find one.

## Keybindings

They are in [`config/hypr/bindings.lua`](../config/hypr/bindings.lua), a plugin's in its own folder. Apps open with Hyper
(Caps Lock, `MOD3`) + a letter or digit, and each opens one app. The first of these that has the key wins:

1. your choice in Settings › Apps › App shortcuts
2. your own `local.lua` or `local.d/*.lua`: `hl.bind("MOD3 + D", …, { description = "Dashboard" })`
3. the default, Nightdrive's or a plugin's

App shortcuts and the key list (⌘⇧K) call your own key by its line in `SHORTCUTS.local.md` (`  Hyper D            Dashboard`),
or else by its `description`. `hl.unbind("MOD3 + D")` in your own file only takes the default away.

## Lists

| File | What is in it |
|---|---|
| [`config/hypr/background-apps`](../config/hypr/background-apps) | the apps ⌘W only hides (Settings › Apps › In the background adds and removes them too) |
| [`config/hypr/reopen-commands`](../config/hypr/reopen-commands) | the programs ⌘⇧U starts again in a closed terminal (editors and the like) |
| [`config/fuzzel/apps-allow.txt`](../config/fuzzel/apps-allow.txt) | the apps the Launcher lists; search finds the rest |

## Optional parts and plugins

- **A one-line part**, such as a web app or an app from dnf or Flathub, is a line in [`plugins.txt`](../plugins.txt). Its
  keybinding goes in `bindings.lua`'s `optional` list and in SHORTCUTS.md, with an `{id}` tag.
- **A part with files of its own** (a top bar module and menu, keys, a service, commands) is a folder in
  [`plugins/`](../plugins), like [`plugins/ferry`](../plugins/ferry). [`plugins/README.md`](../plugins/README.md) explains
  how to make one, with a small example to copy.
- **A plugin of your own** can live in its own repo, with the folder's files at its top: `nightdrive plugins add <git-url>`
  clones it.

## Private additions

Some things don't belong in a public repo, like work tools or a personal dashboard. Keep them in your own private repo and
link them into these git-ignored *local* slots. Nightdrive loads them when they exist:

| Slot | What you can add there |
|---|---|
| `config/hypr/local.d/*.lua` | autostart entries (`require("autostart").daemon("name", "command")`: started again if it dies), window rules, keybindings |
| `config/hypr/background-apps.local`, `reopen-commands.local`, `SHORTCUTS.local.md` | more background apps, more programs ⌘⇧U starts again, your own entries in the shortcut list |
| `config/quickshell/local/` | `<Name>Menu.qml` bar menus, `LauncherExtension.qml` for your own Launcher levels, and `trials`: a line per feature on trial to show (`font`: Launcher › Settings › Theme › Font) |
| `config/fuzzel/apps-allow.local.txt` | more apps shown in the Launcher |
| `config/kitty/local.conf`, `config/ghostty/local.ghostty`, `config/alacritty/local.toml`, `config/foot/local.ini` | your own terminal settings (font, size, keys), over Nightdrive's |
| `config/firefox/user.local.js` | your own Firefox prefs (`user_pref(…)`), after Nightdrive's; written into the profile by `nightdrive update` |
| `config/topbar/local.modules.jsonc`, `status.local`, `local.adjust.conf` | your own bar modules (at the left end of the icons), their status and icon sizes |

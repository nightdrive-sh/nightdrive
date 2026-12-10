# Settings on several machines

`nightdrive sync` works for the settings already in the shared folder: the theme, the top bar, app keys, the launcher's
apps, notifications and their sounds, the screensaver, Home's favorites, the plugins turned off, your themes and
Claude's write instructions ([Where settings are kept](make-it-yours.md#where-settings-are-kept)). The rest of the table
below is still in its old place and moves in area by area; until then this page is also the plan for them.

`nightdrive sync` makes most settings the same on every machine you use: the theme, the top bar, keys, the launcher,
your mail and calendar accounts. What belongs to the hardware stays with each machine: displays, mice, keyboards and
audio devices. It runs when you run it; nothing syncs in the background.

## How it works

- **Where a file is decides whether it syncs.** Shared settings live in `~/.config/nightdrive/settings/`; everything
  else, `~/.local/state/nightdrive/` and the rest of `~/.config/nightdrive/` among it, stays on its machine. There is
  no list of what syncs beside the folder itself.
- **The folder is a git repository**, so every machine has the whole history and merges changes itself.
- **Nightdrive Hub carries it**: your own small server, the same one that syncs the apps' data (Tasks, Notes). Each
  machine uploads only its own file, `<machine>.bundle` (a *git bundle*: the repository's history in a single file),
  and downloads the others'. As no two machines ever write the same file, the Hub needs nothing of its own for settings.
- **A sync** commits this machine's changes, downloads the others' bundles, merges them, applies what changed (the
  tables below) and uploads its own bundle.
- **A conflict is shown, never guessed**: the same setting changed to different values on two machines since they last
  synced. Sync stops before applying anything and shows both values; you pick one for each.
- **Joining**: `nightdrive sync join` (once the machine has joined the Hub) names the machine, by default its hostname,
  which no other machine may use, and takes the settings already on the Hub. This machine's earlier values stay in
  the history. The bundles go in the Hub's collection `settings`, and wait in `~/.local/state/nightdrive/sync/bundles/`.

## Using it

Each machine joins your [Hub](hub.md) first (`nightdrive hub join`), then the settings sync, once:

```sh
nightdrive sync join             # or Settings › Hub › Sync settings…; --name NAME instead of the hostname
nightdrive sync                  # now: what changed here goes, what changed elsewhere comes and shows at once
nightdrive sync --dry-run        # what a sync would send and change, without changing anything
nightdrive sync status [--json]  # what changed here since the last sync, and on the others (as last fetched)
```

The first machine to join puts its settings on the Hub; the next one takes them (its own stay in the history). A
sync prints each setting it changed here (`theme.json › color: "violet" → "teal"`) and says when this machine's
bundle is on the Hub. Settings › Hub has *Sync settings* with the last sync's time.

- **A conflict** stops the sync before it writes anything. In a terminal it shows both values and asks which to keep;
  elsewhere (the launcher's row, a script) it lists them and exits 3, and Settings › Hub's *Choose between two
  values…* opens the terminal. `--keep here` or `--keep there` keeps one side for every conflict.
- **The Hub out of reach** isn't an error: the sync merges what it fetched before, and this machine's changes go to
  the Hub with its next sync (the Hub's timer, or the next `nightdrive sync`).
- **Run it again at any time.** A sync cut off half-way finishes its apply the next time; a setting changed while it
  ran is merged again with the new value.
- Not yet: the areas still in their old place (the tables below).

## This machine's own values

Any setting can differ on one machine, a bigger bar on the laptop or a plugin off on the desktop, without the change
going to the others:

```sh
nightdrive settings override bar opacity=60      # this machine only; without =60 it keeps the value it has now
nightdrive settings share bar opacity            # back to the shared value
nightdrive settings overrides                    # this machine's own values
nightdrive plugins off keyd --here               # a plugin off here only (on --here: on here only)
```

They live in `machines/<machine>/` and sync with the rest, so a reinstalled machine that joins under its old name gets
them back, but only that machine uses them. A change to a key this machine has its own value of stays its own; any
other change goes to every machine. Before `sync join` the folder has the hostname as its name; joining under another
name moves it.

## Folders

```
~/.config/nightdrive/settings/    the git repository that syncs
  theme.json  bar.json  …         one file per area (the tables below)
  mail/  calendar/  claude/  …    an app's own files in a folder of its own
  programs/                       what to install: dnf.txt, flatpak.txt, plugins.txt
  machines/<machine>/             one machine's own values over the shared ones
~/.local/state/nightdrive/sync/   this machine's name, the last sync, the bundles downloaded
```

A file in `machines/<machine>/` wins over the shared file of the same name, only on that machine, key by key (only
the top-level keys it has; `null` there means not set on this machine). Programs read settings through one helper
(`config/hypr/scripts/ndsettings.py`: Python imports it, shell and Lua run it as `nightdrive settings`, QML has
`NdSettings.qml`), which does this overlay, and a change is written to the override when this machine has one for that
key, else to the shared file. A write takes a lock and lands with a rename, so no reader sees half a file.

## File format

- **JSON, written the same way every time**: keys sorted, two-space indent, one key per line, a newline at the end, so
  a change is one readable line in the history.
- **Merged key by key** (by sync itself, beside the files: a git merge in the folder would leave conflict markers
  where the bar reads them): changes to different keys on two
  machines merge by themselves, even keys next to each other, and objects merge the same way inside. A list is one
  value, except a list of things that has no order (startup apps, hidden bar modules), which merges as a set: what
  either machine added or removed. The same key changed to two values is a conflict.
- **Other text files** (the accounts' `.conf` files, Claude's write instructions) merge line by line, as git does. The
  program lists have an id a line, sorted, and merge as sets.

## What syncs

| Setting | Now | In `settings/` | Applied with |
|---|---|---|---|
| Theme | in `settings/` (from `~/.local/state/theme-color`, `nightdrive/theme-look.json`, `theme-name`) | `theme.json` | `theme apply` |
| Your themes | in `settings/` (from `~/.config/nightdrive/themes/`) | `themes/` | – |
| Top bar look | in `settings/` (from `~/.local/state/bar-opacity`, `bar-icons`, `bar-highlight`, `bar-icon-opacity`) | `bar.json` | `bar-style apply` |
| Top bar modules | in `settings/` (from `bar-items.json`) | `bar.json` | – (watched) |
| Clock | `clock-mode`, `date-style` | `clock.json` | – (read at each update) |
| Wallpaper | `~/.local/state/wallpaper/current` (a link) | `wallpaper.json` (the image's name) | `wallpaper restore` |
| Launcher | `launcher.json` | `launcher.json` | – (watched) |
| Launcher's apps | in `settings/` (from `apps.json`) | `apps.json` (`{id: "shown" \| "hidden"}`) | `sync-apps` |
| App shortcuts | in `settings/` (from `app-keys`) | `app-keys.json` (`{KEY: app}`) | `hyprctl reload` |
| Startup apps | `autostart` | `autostart.json` | – (next login) |
| Notifications | in `settings/` (from `notifications.json`, `sounds`); `net-watch` | `notifications.json` | – (watched, read when used) |
| Screensaver | in `settings/` (from `idle`) | `idle.json` | `idle restart` |
| Region | `~/.config/locale.conf` | `region.json` | `nightdrive region set` |
| Browser | `~/.config/nightdrive/firefox` | `firefox.json` | `firefox-prefs apply` |
| Places | `~/.config/nightdrive/places.json` | `places.json` | – |
| Machines to wake | `~/.config/nightdrive/wake.json` | `wake.json` | – |
| Snippets | `~/.config/nightdrive/snippets.json` | through the Hub's own sync instead (planned) | – |
| Text from a screenshot | `~/.config/nightdrive/ocr-languages` | `screenshot.json` | – |
| Translate | `~/.config/nightdrive/translate/` | `translate/` | – |
| Files | `~/.config/nightdrive/files/` | `files/` | – (when it starts) |
| Companion's buttons | `~/.config/nightdrive/companion.json` | `companion.json` | – |
| Claude's access | `~/.config/nightdrive/claude-access.json`, `claude-allowed.json` | `claude/` | – |
| Claude writes | `claude-write.json`; the instructions in `settings/` (from `~/.config/nightdrive/claude-write.txt`) | `claude/write.txt` | – |
| Claude in the bar | `claude-bar-mode*` | `claude/bar.json` | – (watched) |
| Bottom bar | `claude-sessions-bar` (on or off), `bottom-bar.json` (its parts) | `bar.json` | – (watched) |
| Home | the favorites in `settings/` (from `home-favorites`); `home.json`, `~/.config/nightdrive/home-assistant-networks` | `home.json` | – (read when used) |
| Plugins turned off | in `settings/` (from `plugins-off/`, as this machine's own) | `plugins.json` (`{id: "off"}`) | `nightdrive plugins apply` |
| Mail | `~/.config/nightmail/` | `mail/` | – (when it starts) |
| Contacts | `~/.config/contacts/accounts.conf` | `contacts/` | – |
| Calendar | `~/.config/calendar/calendars.conf`, `colors.json` | `calendar/` | – (its next sync) |
| Recorder | `~/.config/recorder/settings.json`, but the mic | `recorder/` | – |
| Deck | `~/.config/deck/config.toml` (`bitrate`, `lastfm_user`) | `deck.json` | written to `config.toml` (Deck knows nothing of Nightdrive) |
| Programs | – | `programs/` | the missing ones installed |

Without a folder, the files are in `~/.local/state/nightdrive/`. Region, Browser and Deck keep writing the files other
programs read (`locale.conf`, Firefox's profile, Deck's `config.toml`): those are written from the setting, not synced
themselves.

## What stays with each machine

| | Why |
|---|---|
| Displays: `display`, `arrangement`, `virtual-displays`, `config/hypr/local.lua` | the machine's own screens, scale and keyboard |
| Mouse wheel speed: `mouse-scroll` | the mouse |
| Audio: `eq-last`, `airpods/`, `anc/`, `max-volume/`, `jack/` | the machine's audio devices |
| Night light: `nightlight` | on or off for the screen you are at, like a lamp |
| Recorder's mic | the machine's microphones |
| VNC Display: `~/.config/nightdrive/vnc-display/` | the devices paired with this machine, and its key |
| Backup: `backup.conf`, `backup-excludes.txt` | each machine backs up its own disk |
| Claude: `claude-leads`, `mcp-install.json` | the sessions running here; where Nightdrive is installed |
| The update channel | the branch of this machine's checkout |

## What never syncs

- **Secrets**: passwords stay in each machine's keyring (`secret-tool`), Home Assistant's token in its file. After a
  sync brings a mail, contacts or calendar account, sync says which ones still need their password on this machine.
- **History and one-time state**: Claude's undo log, usage, questions and leads; Deck's and Tasks' undo and trash;
  reminders and scheduled runs (they fire on the machine that made them, else twice); seen places, failed units,
  crash reports muted, the welcome and the apps once offered, plugins' installed markers, the launcher's history.
- **Files written from settings**: `~/.cache`, GTK and dconf, `hypridle.conf`, `plugins.d/`.
- **App data**: Tasks, Notes and the rest go through the Hub's own sync, by file, not by `nightdrive sync`.
- **Deck's data and keys**: its shelf, Curated and history (`~/.local/share/deck`) go through the Hub's own sync
  ([Hub › Deck](hub.md#deck)); its API keys (`~/.config/deck/keys.toml`) stay on each machine.
- **Your private additions** (the git-ignored local slots): they are already a repository of your own.

## Decisions

- **Plugins**: which are installed is a program list (`programs/plugins.txt`): a missing one is installed, unless it
  doesn't fit the machine (its `plugin.conf`). Off is shared; a plugin useless on one machine is turned off there only
  (`nightdrive plugins off NAME --here`). The ones turned off before this became each machine's own value.
- **Programs**: only added, never removed by sync; a package for another architecture is skipped.
- **Startup apps** are shared; an app not installed is skipped.
- **Wallpaper** is shared by name: Nightdrive's own images work everywhere, one of yours (`~/Pictures/Wallpapers`) only
  where it is; elsewhere the wallpaper stays as it was.
- **Screensaver** times are shared, a preference like the theme. A machine that wants others overrides them.
- **Mail, Contacts and Calendar**: accounts and settings are shared, signatures with them; passwords are not (above).

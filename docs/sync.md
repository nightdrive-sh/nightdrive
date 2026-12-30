# Settings on several machines

`nightdrive sync` makes your settings the same on every machine you use, and installs there the programs you
installed on another ([Programs](#programs)). What belongs to the hardware stays with each machine: displays, mice,
keyboards and audio devices.

Today it syncs the settings already in the shared folder: the theme, the top bar and its clock, the region, app keys,
the launcher and its apps, the startup apps, notifications and their sounds, the screensaver, Home's favorites, Files
as the Open and Save window, the plugins turned off, your themes, the Claude accounts turned off and Claude's write instructions ([Where settings are
kept](make-it-yours.md#where-settings-are-kept)). The rest of the table below (mail and calendar accounts among them)
moves in area by area; until then this page is also the plan for them.

A change comes to a machine only when you run `nightdrive sync` there: the Hub carries what each machine sent, but
nothing changes on a machine without you.

## Using it

Each machine joins your [Hub](hub.md) first (`nightdrive hub join`), then the settings sync, once:

```sh
nightdrive sync join             # or Settings › Hub › Sync settings…; --name NAME instead of the hostname
nightdrive sync                  # now: what changed here goes, what changed elsewhere comes and shows at once
nightdrive sync --dry-run        # what a sync would send and change, without changing anything
nightdrive sync status [--json]  # what isn't sent yet, a conflict, and what changed on the others (as last fetched)
```

- **Join first on the machine set up the way you like.** The first machine to join puts its settings on the Hub; the
  next one takes them, and its own stay in the history. Only what no machine there has set yet comes from the new one.
- **A sync prints each setting it changed here** (`theme.json › color: "violet" → "teal"`) and says when this
  machine's bundle is on the Hub. What the others changed that this machine doesn't use (their own values, or a
  setting it has its own value of) is listed apart.
- **Settings › Hub** has *Sync settings* with the last sync's time; in the [Settings window](settings.md) it is a row of Backup & Hub.
- **A conflict** stops the sync before it writes anything. In a terminal it shows both values and asks which to keep;
  elsewhere (the launcher's row, a script) it lists them and exits 3, and Settings › Hub's *Choose between two
  values…* opens the terminal. `--keep here` or `--keep there` keeps one side for every conflict.
- **The Hub out of reach** isn't an error: the sync merges what it fetched before, and this machine's changes go to
  the Hub with its next sync (the Hub's timer, or the next `nightdrive sync`).
- **Run it again at any time.** A sync cut off half-way finishes its apply the next time; a setting changed while it
  ran is merged again with the new value.
- **Over ssh** it applies to the desktop you are logged in to there, as from a terminal on it.
- Not yet: the areas still in their old place (the table below). `sync join` ends with their names: set those on the
  new machine yourself.

## This machine's own values

Any setting can differ on one machine, a bigger bar on the laptop or a plugin off on the desktop, without the change
going to the others:

```sh
nightdrive settings override bar opacity=60      # this machine only; without =60 it keeps the value it has now
nightdrive settings share bar opacity            # back to the shared value
nightdrive settings overrides                    # this machine's own values
nightdrive plugins off keyd --here               # a plugin off here only (on undoes it)
```

- They live in `machines/<machine>/` and sync with the rest, but only that machine uses them.
- A change to a key this machine has its own value of stays its own; any other change goes to every machine.
- **A reinstalled machine** gets them back by joining under its old name: in a terminal `sync join` asks whether the
  machine of that name is this one (`--reinstalled` says so without asking).
- Before `sync join` the folder has the hostname as its name; joining under another name moves it.

## Programs

What you install yourself goes on a list, `programs.json`, and a sync installs on each machine what it is missing: dnf
packages, Flatpak apps, Nightdrive's plugins (one from elsewhere from its address) and web apps. It only adds: a sync
never removes anything.

```sh
nightdrive sync programs                          # the list, and each one's state here: installed, missing, unavailable, not here
nightdrive sync programs install                  # installs the missing ones, after saying what comes (--yes)
nightdrive sync programs skip flatpak org.gimp.GIMP   # never on this machine (unskip: again)
nightdrive sync programs add dnf htop             # one installed before the list kept track (forget takes it off)
```

- **The list follows you**: what you install or remove from the launcher (Install, Remove, Webapp), with
  `nightdrive software`, Claude's tools, `nightdrive plugins install|remove` or an app's own command (`garage install`,
  `garage uninstall`) goes on it or off it.
- **What a machine had before** is read once, at its first sync: your own Flatpak apps and web apps, and the plugins
  you installed that don't come by default, Nightdrive's own apps like Photos and Forge among them. dnf packages aren't (Fedora's and Nightdrive's own would come along), nor
  is one installed with `sudo dnf install` in a terminal: add those with `sync programs add dnf NAME`.
- **Asked first**: in a terminal a sync lists what comes and asks. Elsewhere (Settings › Hub's *Sync settings*, a
  script) it only says what is missing, and Settings › Hub has *Install programs from your other computers…*, which
  opens a terminal: dnf asks for your password there, and a plugin's installer may ask its own questions.
- **A plugin from elsewhere** asks first whether you trust its address (`plugins add`'s question), as its code runs
  as you.
- **Not for this machine**: a package that isn't in this machine's repositories (another architecture's, Asahi's ARM
  or a PC's x86, or a repository only the other machine has) and a Flatpak that Flathub hasn't got for it are skipped
  and named. Settings › Hub doesn't offer it again (`unavailable` on the list); an install looks again, whatever you
  answer it.
- **A failed install** is named; the rest go on, and it is offered again with the next sync.
- **Not here**: `skip` keeps one off this machine and on the list for the others: it is this machine's own value
  (`machines/<machine>/programs.json`, the program's key set to `null`). Uninstalling it here afterwards leaves it on the list too.
- **Removed elsewhere**: a program removed on another machine leaves the list. A sync here, `sync status` and
  Settings › Hub say it is still installed until you remove it here yourself, if you want to. `sync programs forget`
  only takes it off the list: it stays installed where it is, and the other machines say nothing.
- An install through `nightdrive software` (or Claude) that is still running after its wait isn't put on the list:
  `sync programs add` puts it there.

## What syncs

| Setting | Now | In `settings/` | Applied with |
|---|---|---|---|
| Theme | in `settings/` (from `~/.local/state/theme-color`, `nightdrive/theme-look.json`, `theme-name`) | `theme.json` | `theme apply` |
| Your themes | in `settings/` (from `~/.config/nightdrive/themes/`) | `themes/` | – |
| Top bar look | in `settings/` (from `~/.local/state/bar-opacity`, `bar-icons`, `bar-highlight`, `bar-icon-opacity`) | `bar.json` | `bar-style apply` |
| Top bar modules | in `settings/` (from `bar-items.json`) | `bar.json` | – (watched) |
| Clock | in `settings/` (from `clock-mode`, `date-style`) | `clock.json` (`mode`, `style`) | – (read at each update) |
| Launcher | in `settings/` (from `launcher.json`) | `launcher.json` | – (watched) |
| Launcher's apps | in `settings/` (from `apps.json`) | `apps.json` (`{id: "shown" \| "hidden"}`) | `sync-apps` |
| App shortcuts | in `settings/` (from `app-keys`) | `app-keys.json` (`{KEY: app}`) | `hyprctl reload` |
| Startup apps | in `settings/` (from `autostart`) | `autostart.json` (`{id: "on"}`) | – (next login) |
| Background apps | in `settings/` (Settings › Apps › In the background; `background-apps.local` stays on each machine) | `background.json` (`{name: class regex \| "off"}`) | `hyprctl reload` |
| Notifications | in `settings/` (from `notifications.json`, `sounds`); `net-watch` | `notifications.json` | – (watched, read when used) |
| Screensaver | in `settings/` (from `idle`) | `idle.json` | `idle restart` |
| Region | in `settings/` (read from `~/.config/locale.conf`, which stays) | `region.json` | `nightdrive region apply` |
| Browser | `~/.config/nightdrive/firefox` | `firefox.json` | `firefox-prefs apply` |
| Locations | `~/.config/nightdrive/places.json` | `places.json` | – |
| Machines to wake | `~/.config/nightdrive/wake.json` | `wake.json` | – |
| Text from a screenshot | `~/.config/nightdrive/ocr-languages` | `screenshot.json` | – |
| Screen recording's sound | in `settings/`: the microphone and the computer's sound, recorded or not | `screen-recording.json` | – (read when it records) |
| Translate | `~/.config/nightdrive/translate/` | `translate/` | – |
| Files | `~/.config/nightdrive/files/` | `files/` | – (when it starts) |
| Files as the Open and Save window | in `settings/` (from what `files picker` had put in place; an off from then is this machine's own); unset it is on | `files.json` (`picker`: `on` \| `off`) | `files picker apply` (off at once, on from the next login) |
| Companion's buttons | `~/.config/nightdrive/companion.json` | `companion.json` | – |
| Companion's home | in `settings/`: the order and sizes of its tiles, a phone's and an iPad's | `companion.json` (`home-phone`, `home-pad`, `home-phone-sizes`, `home-pad-sizes`) | – (read when used) |
| Claude's access | `~/.config/nightdrive/claude-access.json`, `claude-allowed.json` | `claude/` | – |
| Claude writes | `claude-write.json`; the instructions in `settings/` (from `~/.config/nightdrive/claude-write.txt`) | `claude/write.txt` | – |
| Claude in the bar | `claude-bar-mode*` | `claude/bar.json` | – (watched) |
| Claude accounts turned off | in `settings/` | `claude-accounts.json` (`{name: "off"}`) | – (read when used) |
| Bottom bar | `claude-sessions-bar` (on or off), `bottom-bar.json` (its parts) | `bar.json` | – (watched) |
| Home | the favorites in `settings/` (from `home-favorites`); `home.json`, `~/.config/nightdrive/home-assistant-networks`; the Home app's groups and their pages (`rooms` in `home.json`; the scripts it runs without asking, and the changes ⌘Z takes back, stay on each machine) | `home.json` | – (read when used) |
| Plugins turned off | in `settings/` (from `plugins-off/`, as this machine's own) | `plugins.json` (`{id: "off"}`) | `nightdrive plugins apply` |
| Mail | `~/.config/nightmail/` | `mail/` | – (when it starts) |
| Contacts | `~/.config/contacts/accounts.conf` | `contacts/` | – |
| Calendar | `~/.config/calendar/calendars.conf`, `colors.json` | `calendar/` | – (its next sync) |
| Recorder | `~/.config/recorder/settings.json`, but the mic | `recorder/` | – |
| Photos | in `settings/`: the folders hidden from the timeline | `photos.json` (`hidden`) | – (read when used) |
| Podcasts | in `settings/`: how far back and on a skip goes, and whether Up Next is downloaded automatically | `podcasts.json` (`back`, `on`, `downloads`) | – (watched) |
| Maps | in `settings/`: the default travel mode, the units, which charging points show, your electric car with its charge at the start, winter's extra and the least charges you want left, whether Maps may find your location and whether Home and Work have been asked for (they are Locations; its favourites go through the [Hub](hub.md#maps-favourites)) | `maps.json` (`mode`, `units`, `chargerPower`, `chargerPlug`, `car`, `carStart`, `carWinter`, `carWinterOn`, `carLeastStop`, `carLeastEnd`, `locate`, `homeAsked`) | – (watched) |
| Forge in the top bar | in `settings/` (what it shows, changed with a right click on its icon) | `forge.json` (`bar`) | – (read at each update) |
| Controllers | in `settings/`: the action of each knob, pad and button you changed (`"launchkey-mk3.knob1": "volume.system"`, `""` for none) | `controllers.json` | – (watched) |
| Studio | in `settings/`: the metronome, on or off, its volume and the count-in | `studio.json` | – (watched) |
| Deck | `~/.config/deck/config.toml` (`bitrate`) | `deck.json` | written to `config.toml` (Deck knows nothing of Nightdrive) |
| Forge's materials | in `settings/`: your own values of a material (its temperatures, fan, flow …), over its bundled profile, and the materials you made (PLA+) | `forge.json` (`materials`, `custom_materials`, `deleted_materials`) | – (read when it slices) |
| Programs | in `settings/` (from now on, and what each machine had before: read once) | `programs.json` | the missing ones installed, asked first |

Without a folder, the files are in `~/.local/state/nightdrive/`. Region, Browser and Deck keep writing the files other
programs read (`locale.conf`, Firefox's profile, Deck's `config.toml`): those are written from the setting, not synced
themselves.

## What stays with each machine

| | Why |
|---|---|
| Displays: `display`, `arrangement`, `virtual-displays`, `config/hypr/local.lua` | the machine's own screens, scale and keyboard |
| Wallpaper: `~/.local/state/wallpaper/current` | picked for each machine and its screen |
| Mouse wheel speed: `mouse-scroll` | the mouse |
| Audio: `eq-last`, `airpods/`, `anc/`, `max-volume/`, `jack/` | the machine's audio devices |
| Night light: `nightlight` | on or off for the screen you are at, like a lamp |
| Font: `font` (Settings › Theme › Font) | for now, while the fonts are on trial |
| Recorder's mic | the machine's microphones |
| VNC Display: `~/.config/nightdrive/vnc-display/` | the devices paired with this machine, and its key |
| Backup: `backup.conf`, `backup-excludes.txt` | each machine backs up its own disk |
| Photos Cloud: `photos-cloud.json` | one machine writes a library's cloud, the others only look at it |
| Photos from iCloud: `photos-icloud.json` | one machine fetches them, and its session with Apple is its own |
| Claude: `claude-leads`, `mcp-install.json` | the sessions running here; where Nightdrive is installed |
| The update channel | the branch of this machine's checkout |

## What never syncs

- **Secrets**: passwords stay in each machine's keyring (`secret-tool`), Home Assistant's token in its file. After a
  sync brings a mail, contacts or calendar account, sync says which ones still need their password on this machine.
- **History and one-time state**: Claude's undo log, usage, questions and leads; Deck's and Tasks' undo and trash;
  reminders and scheduled runs (they fire on the machine that made them, else twice; the
  [Hub](hub.md#reminders-on-the-hub) can tell your phone a reminder while that machine is off); seen locations, failed units,
  crash reports muted, the welcome and the apps once offered, plugins' installed markers, the launcher's history.
- **Files written from settings**: `~/.cache`, GTK and dconf, `hypridle.conf`, `plugins.d/`.
- **App data**: Tasks, Notes, Maps' favourites, Reader's feeds and marks and the rest go through the Hub's own sync, by file, not by `nightdrive sync`.
- **Deck's data and keys**: its shelf, Curated and history (`~/.local/share/deck`) go through the Hub's own sync
  ([Hub › Deck](hub.md#deck)); its API keys (`~/.config/deck/keys.toml`) stay on each machine.
- **Your private additions** (the git-ignored local slots): they are already a repository of your own.

## Decisions

- **Plugins**: which are installed is part of the program list: a missing one is installed, unless this machine
  skips it. Off is shared; a plugin useless on one machine is turned off there only
  (`nightdrive plugins off NAME --here`). The ones turned off before this became each machine's own value.
- **Programs**: only added, never removed by sync; a package for another architecture is skipped and named.
- **Startup apps** are shared; an app not installed is skipped. One off on this machine only:
  `nightdrive settings override autostart ID.desktop=off`.
- **Wallpaper** isn't synced: each machine keeps the one picked on it.
- **Screensaver** times are shared, a preference like the theme. A machine that wants others overrides them.
- **Mail, Contacts and Calendar**: accounts and settings are shared, signatures with them; passwords are not (above).

## How it works

- **Where a file is decides whether it syncs.** Shared settings live in `~/.config/nightdrive/settings/`; everything
  else, `~/.local/state/nightdrive/` and the rest of `~/.config/nightdrive/` among it, stays on its machine. There is
  no list of what syncs beside the folder itself.
- **The folder is a git repository**, so every machine has the whole history and merges changes itself.
- **Nightdrive Hub carries it**: your own small server, the same one that syncs the apps' data (Tasks, Notes). Each
  machine uploads only its own file, `<machine>.bundle` (a *git bundle*: the repository's history in a single file),
  and downloads the others'. As no two machines ever write the same file, the Hub needs nothing of its own for settings.
- **A sync** commits this machine's changes, downloads the others' bundles, merges them, applies what changed (the
  tables above) and uploads its own bundle.
- **A conflict is shown, never guessed**: the same setting changed to different values on two machines since they last
  synced. Sync stops before applying anything and shows both values; you pick one for each.
- **Joining**: `nightdrive sync join` (once the machine has joined the Hub) names the machine, by default its hostname,
  which no other machine may use, and takes the settings already on the Hub. This machine's earlier values stay in
  the history. The bundles go in the Hub's collection `settings`, and wait in `~/.local/state/nightdrive/sync/bundles/`.

## Folders

```
~/.config/nightdrive/settings/    the git repository that syncs
  theme.json  bar.json  …         one file per area (the tables above)
  mail/  calendar/  claude/  …    an app's own files in a folder of its own
  programs.json                   the programs to install where they are missing (Programs, above)
  machines/<machine>/             one machine's own values over the shared ones
~/.local/state/nightdrive/sync/   this machine's name, the last sync, the bundles downloaded
```

- **A file in `machines/<machine>/` wins** over the shared file of the same name, only on that machine, key by key
  (only the top-level keys it has; `null` there means not set on this machine).
- **Programs read settings through one helper**, which does this overlay: `config/hypr/scripts/ndsettings.py`
  (Python imports it, shell and Lua run it as `nightdrive settings`, QML has `NdSettings.qml`).
- **A change** is written to the override when this machine has one for that key, else to the shared file. A write
  takes a lock and lands with a rename, so no reader sees half a file.

## File format

- **JSON, written the same way every time**: keys sorted, two-space indent, one key per line, a newline at the end, so
  a change is one readable line in the history.
- **Merged key by key** by sync itself, beside the files (a git merge in the folder would leave conflict markers where
  the bar reads them). Changes to different keys on two machines merge by themselves, even keys next to each other,
  and objects merge the same way inside. The same key changed to two values is a conflict.
- **A list is one value**, except a list of things that has no order (hidden bar modules, Home's favorites), which merges
  as a set: what either machine added or removed.
- **Other text files** (the accounts' `.conf` files, Claude's write instructions) merge line by line, as git does.
- **The program list** has a key per program (`"dnf:htop": {}`, `"flatpak:org.gimp.GIMP": {}`, a web app's
  `"webapp:clockify": {"name": …, "url": …}`), so it merges as a set: what any machine added or removed.

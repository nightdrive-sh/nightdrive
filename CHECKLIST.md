# Checklist for a new app or feature

The questions to go through when planning a new app or feature and again before calling it done, so nothing is left
to memory. The plan (the task's note) says which apply and which don't, in a word each: "Launcher row: yes, Settings:
no (nothing to set)". Each line links to how it is done; this file only asks.

## Its place on the desktop

- Launcher: a row at the root, in Tools or Settings, a level of its own, a search result? ([AGENTS.md › Recipes › Launcher level](AGENTS.md), [plugins/README.md › The menu](plugins/README.md#the-menu), Pages in the Launcher)
- Top bar: an icon with a status and a menu, or a click? ([plugins/README.md › The top bar module](plugins/README.md#the-top-bar-module-modulejsonc-and-status), [The menu](plugins/README.md#the-menu); in the core: AGENTS.md › Recipes › Bar icon and menu)
- The clock menu's Today, a dialog of its own in the shell? ([plugins/README.md › What a folder can hold](plugins/README.md#what-a-folder-can-hold): `<Name>Today.qml`, `<Name>Dialog.qml`)
- Settings: a page or rows in Settings, an app's own settings panel reached from Settings › Apps (`<cmd> settings`)? ([kit/README.md](config/quickshell/kit/README.md), `AppPanel`, app.sh's `settings`; `config/quickshell/InstallLevels.qml` ndapps)
- Keys: Hyper + a letter for an app, ⌘⇧ / ⌘⌥ for a desktop feature, and no clash with ⌘ + a letter? ([AGENTS.md › Recipes › Keybinding](AGENTS.md), [plugins/README.md › Keys](plugins/README.md#keys-bindingslua-and-shortcutsmd))
- Its lines in `SHORTCUTS.md` (the key list, ⌘⇧K) and `Keys:` in the plugin's README? ([plugins/README.md › Keys](plugins/README.md#keys-bindingslua-and-shortcutsmd), [The page](plugins/README.md#the-page-readmemd))
- An app: started from `config/quickshell/kit-example`, its shared keys (j k, h l, Tab, s x c v, d, r, n, /, ?; [kit/SharedKeys.js](config/quickshell/kit/SharedKeys.js)) from `AppKeys` with no key code of its own ([kit/README.md › The shared keys in an app](config/quickshell/kit/README.md#the-shared-keys-in-an-app)), its key sheet taking their rows with `Shared.line`, its files in `APPS` of `kit/sharedkeys_test.py`, an `appkeys_test.py` that presses them (`kit/appkeys_case.py`), and a key of its own only where none of those means anything (else an exception there, with why)?
- Window rules, ⌘Q behaviour, start at login? ([plugins/README.md › hyprland.lua](plugins/README.md#hyprland-settings-hyprlandlua), `quit-commands`)
- Its icon: a Lucide name in `plugin.conf` and the bar, an app's SVG and `.desktop` in `share/`, its wordmark? ([plugins/README.md › plugin.conf](plugins/README.md#pluginconf), `plugins/inbox/share/`, kit's `AppTitle` and `logo/app_wordmark.py`)
- A default app it should be (mailto:, a file type), or a Files extension? (Settings › Apps › Default apps, `nautilus-python/` in [What a folder can hold](plugins/README.md#what-a-folder-can-hold))

## Claude

- Claude in the app itself: does talking do a step better than a form, such as setting it up ("I like games" and it suggests what to follow) or changing something in your own words, and does the app work without Claude too? ([kit/README.md](config/quickshell/kit/README.md), `ClaudeChat`)
- Ask Claude: what would the user ask or tell it about this app, do its tools cover that, and should they work on the Hub while the computer is off? ([docs/hub.md › Ask Claude on the Hub](docs/hub.md#ask-claude-on-the-hub), `TOOLS` in `config/mcp/hub_profile.py`)
- Tools for Claude in `mcp.json` (or the core's `config/mcp/tools/`): their class (read, change with undo, act) and Access area, or `mcp=none` on purpose? ([plugins/README.md › Tools for Claude](plugins/README.md#tools-for-claude-mcpjson), [docs/claude.md › Access](docs/claude.md#settings--claude--access))
- `--json` output wherever a script, a tool or the window reads it? ([plugins/README.md › Tools for Claude](plugins/README.md#tools-for-claude-mcpjson))
- Signals for rules in `signals.json` (what happened, which area may see it), sent with `signals emit`? ([docs/signals.md › For plugins and scripts](docs/signals.md#for-plugins-and-scripts); a new sender: `.github/ci/bus_isolation_test.py`)
- Private data in its output masked, and what Claude never gets left out? (`mask` in [Tools for Claude](plugins/README.md#tools-for-claude-mcpjson), [docs/claude.md](docs/claude.md))
- Set up with Claude: `setup`, `configured`, `steps.md` for Welcome? ([plugins/README.md › plugin.conf](plugins/README.md#pluginconf), [steps.md](plugins/README.md#setting-up-by-hand-stepsmd))

## Telling the user

- A notification: as a signal's default rule (`--or-notify`), not `notify-send`, so the user can mute it? ([docs/signals.md › For plugins and scripts](docs/signals.md#for-plugins-and-scripts))
- Something to look at later rather than now: an Inbox message instead of a notification? ([docs/inbox.md](docs/inbox.md))
- Something with a date: a task in Tasks? ([plugins/tasks/README.md](plugins/tasks/README.md))
- A failing service noticed (the service watch's notification) and errors shown in its window, not only in a log? ([plugins/README.md › Services and commands](plugins/README.md#services-and-commands-systemd-bin-and-nautilus-python))

## Other devices and away

- Its data synced through the Hub between computers, and its conflicts and deletions settled? ([docs/hub.md](docs/hub.md))
- Its settings on several machines: which sync and which stay with each one? ([docs/sync.md](docs/sync.md))
- On the phone or iPad through Companion: the app itself to use there, or only a card, a button, its messages? ([docs/companion.md](docs/companion.md))
- Has it a Companion view already? Then that view changes in the same change, built from the web kit's twins of the kit parts it uses ([config/companion/kit/README.md](config/companion/kit/README.md)).
- While the computer is asleep, off or offline: can it still be used in Companion (its own copy through the Hub, as Tasks, Notes and Inbox), or what does the phone see then, and does the computer catch up? ([docs/hub.md](docs/hub.md), [docs/companion.md › Away](docs/companion.md))
- Its data in the backup, and its caches left out? ([docs/backup.md](docs/backup.md))

## Reaching users

- Documentation: README, `docs/*.md` or the plugin's README, in the same commit, short? (AGENTS.md › Documentation, [plugins/README.md › The page](plugins/README.md#the-page-readmemd))
- A new `##` section or `docs/` file given a place in the website's `data/docs.json` (nightdrive-website)? (AGENTS.md › Documentation)
- A line for the next release's notes? (AGENTS.md › Done)
- Reaches an existing install: `nightdrive update` (an app installed once, `install --update`), and `link.sh` for a new linked file? ([plugins/README.md › plugin.conf](plugins/README.md#pluginconf), AGENTS.md › Pitfalls, [Updating](docs/updating.md))
- Installs, turns off and on, and removes cleanly: `install` run again is safe, `installed` quick, `units` stopped, nothing left behind? ([plugins/README.md › plugin.conf](plugins/README.md#pluginconf), [Off and on](plugins/README.md#off-and-on))
- Fine installed and never set up, and on a machine without its hardware or account? ([plugins/README.md › plugin.conf](plugins/README.md#pluginconf))
- Its `version` raised? ([plugins/README.md › Versions](plugins/README.md#versions))

## Quality

- Tests that CI runs, their packages in `.github/ci/packages.txt`, skipping without a tool, never on the user's bus? (AGENTS.md, the checks at the top)
- `bin/nightdrive verify` clean, with shots at the widths it opens at (1400, 720, 560, 420)? (AGENTS.md)
- Small files planned from the start, under the size guard? (AGENTS.md › Conventions)
- Colours from `Theme.*`, text sizes by role, fonts `Theme.font` / `c.mono`, icons `Icons`, the kit's parts reused, a page's top `AppPageHeader` with `AppHeaderButton`s and `ClaudeButton` (no sizes of its own)? ([plugins/README.md › The menu](plugins/README.md#the-menu), [kit/README.md](config/quickshell/kit/README.md))
- Dates, times and numbers the user's way (`Regional`, `region.py`)? ([kit/README.md](config/quickshell/kit/README.md))
- An app reloads once its files have settled (`AppReload {}`) and keeps its place over the reload (`AppKeep`) and over a restart, an update or a crash (`AppPlace`), and what is written and not saved over a crash (`AppDraft`)? ([kit/README.md](config/quickshell/kit/README.md))
- `nightdrive plugin check` and `nightdrive sandbox check` clean, and tried in the sandbox or a test window? ([plugins/README.md › Trying it out](plugins/README.md#trying-it-out), [docs/sandbox.md](docs/sandbox.md))
- Nothing personal in the repo, machine-specific values as named constants, private parts in the local slots? (AGENTS.md › Conventions, [docs/make-it-yours.md](docs/make-it-yours.md#private-additions))

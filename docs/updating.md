# Updating

Nightdrive checks for changes every six hours, and a notification with an **Update** button tells when there are some. You
can also update from the Launcher (**Update**) or a terminal:

```sh
nightdrive update
```

- **Your own edits stay.** A repo with uncommitted changes or commits of its own is skipped, and the end of the update
  says why and what to run. One update runs at a time.
- **Stable** (the `main` branch) gets tested releases, each with notes on what's new ([changelog](../CHANGELOG.md)).
  **Development** (`dev`) gets every change first. Launcher › Settings › Update channel switches.
- **A new app** of Nightdrive's comes with an update, once. Remove it, and it stays removed.

## The nightdrive command

The same command reaches the settings from a terminal. `nightdrive` alone lists everything; these are the most useful:

| Command | What it does |
|---|---|
| `nightdrive update` | Updates Nightdrive and the system |
| `nightdrive version` | The release you have, and the channel |
| `nightdrive restart` | Restarts the top bar, the menus and the notifications (the list stays, without its buttons) |
| `nightdrive theme color teal` | Changes the theme colour |
| `nightdrive wallpaper set IMAGE` | Changes the wallpaper |
| `nightdrive apps install garage` | Installs one of Nightdrive's apps |
| `nightdrive plugins` | The optional parts; `plugins install ID…` installs one or several, `plugins off ID` hides it |
| `nightdrive remind 15 "Tea"` | A reminder in 15 minutes |
| `nightdrive schedule 14:45 "make"` | Runs a command later, once |
| `nightdrive ask "Fix the clock"` | Claude Code in a new terminal, with that as its first message |

The rest are in [The nightdrive command](commands.md).

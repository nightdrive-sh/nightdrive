# Settings

Every setting of the desktop in one window: the pages in a sidebar, and a search over them all. Hyper S opens it, or
`settings` in a terminal, or *Settings window* in the Launcher.

It is being built page by page. A setting with an arrow (↗) opens elsewhere for now: in the Launcher's Settings, which
stays as it was, or in an app's own settings.

## Finding a setting

- **Search** (`/` or ⌘F) finds a setting by its name or by what it is about: *wallpaper* finds Background, *ssh* finds
  Remote login. Enter opens its page with the setting picked, Enter again opens the setting.
- **What this computer doesn't have** isn't listed: Battery on a desktop, Tailscale before it is installed.

The keys are the ones [every app has](app-keys.md); `?` shows them.

## From a terminal

| Command | What it does |
|---|---|
| `settings` | Opens the window, or brings it forward |
| `settings sound` | Opens it at a page |
| `settings night-light` | Opens it at a page with that setting picked |
| `settings list` | The pages and settings by these names; `settings --json` for scripts |

`nightdrive settings` is another command: it reads and writes the [shared settings](sync.md)' files.

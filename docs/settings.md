# Settings

Every setting of the desktop in one window: the pages in a sidebar, and a search over them all. Hyper S opens it, or
`settings` in a terminal, or *Settings window* in the Launcher.

Appearance, Behaviour, Sound and Region are set here. The other pages are on their way: a setting with an arrow (↗)
opens elsewhere, in the Launcher's Settings or an app's own. The Launcher's Settings stays as it was, and both change the
same settings.

## Changing a setting

- **Enter or a click** turns a switch, or opens the choices. Themes, colors, sounds and the scroll speed apply as they
  are picked and the choices stay open, so you can try one after another; Esc closes them.
- **A slider** moves with ← →, and Enter mutes a volume.
- **Top bar › Items**: ⌥↑ ⌥↓ move an item (or ⌘-drag it in the bar itself).
- **Background**: your own pictures come first; `d` moves one of them to the trash.
- **Region** sets how dates and times are written, and the week's first day. The language stays.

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

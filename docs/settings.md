# Settings

Every setting of the desktop in one window: the pages in a sidebar, and a search over them all. Hyper S opens it, or
`settings` in a terminal, or *Open settings view*, the first row of the Launcher's Settings.

All of them are set here, [Arrange displays](#arrange-displays) and [Claude's access](claude.md#settings--claude--access)
too; one with an arrow (↗) opens an app's own settings. The Launcher's Settings has them too, and both change the same
settings.

## Changing a setting

- **Enter or a click** turns a switch, or opens the choices. Themes, colors, sounds and the scroll speed apply as they
  are picked and the choices stay open, so you can try one after another; Esc closes them.
- **A slider** moves with ← →, and Enter mutes a volume.
- **Top bar › Items** and Dictation's microphones: ⌥↑ ⌥↓ move one (an item also with ⌘-drag in the bar itself).
- **A setting you write** (✎: Computer name) opens a field: Enter saves, Esc doesn't. A row with a plus adds one.
- **A row with a bin** (an instruction, an app Claude writes leaves out) goes with `d`, Enter or a click on the bin, after a question.
- **Update channel** asks first, then switches and updates in a terminal.
- **Computer name and Remote login** may ask for your password; cancelled, they stay as they were.
- **Wi-Fi** lists the networks: Enter joins one, and asks for the password of a new one. The one in use opens to its addresses
  (Enter or `c` copies one), Disconnect and Forget; `d` forgets any saved one, its password too.
- **[Locations](reminders.md#locations)** names the network you are on, and a location opens to its networks.
- **Tailscale**: Enter on a machine copies its address.
- **Headphones** (Sound), while they are connected: battery, listening mode, music or calls, equalizer and volume limit.
- **[Printers](printing.md)** (System): Enter makes one the default, `d` cancels a job, and a test page asks first.
- **Other displays** (Displays, with [Screen Mirroring](../plugins/mirroring/README.md) or
  [VNC Display](../plugins/vnc-display/README.md) installed): Enter on an AirPlay device mirrors to it, and stops it. The code
  a new one asks for is typed on the row that comes on top. A VNC device opens to its own settings and how to connect.
- **[Rules](signals.md#rules)** (Behaviour): `d` removes one of yours; Nightdrive's own notifications are switches.
- **Bluetooth**: Enter connects a device, disconnects a connected one, or pairs a new one that Scan for devices found.
- **[Default apps](desktop.md#default-apps)**: *Find more to install…* opens the Launcher's Install › Software.
- **[App shortcuts](desktop.md#app-shortcuts)**: Add a shortcut asks for the app, then a free Hyper key. A key in use opens to
  its app and key to change, its default to put back, and No app, which leaves the key free.
- **Startup and In the background** list every app, those on first. The search there (`/`) finds an app, also one hidden from
  the Launcher's Apps; Esc brings the whole list back.
- **Nightdrive apps**: one turned off hides from the desktop and its services stop, on [every computer that syncs](sync.md).
  Installing and removing are in the Launcher.
- **Firefox** takes its changes when it restarts. **Home Assistant** picks the kinds of devices the Launcher shows.
- **Background**: your own pictures come first; `d` moves one of them to the trash. The arrows move in the grid, and ← in its
  first column goes back.
- **[Backup](backup.md)**: Back up now runs in the background and shows how far it is. Kept backups lists them (Enter copies an
  id for `restore`), Files that couldn’t be read names them, and What is left out… opens the list to edit.
- **[Hub](hub.md)** and **[Sync settings](sync.md)** open to their state, *Sync now* and each app's last sync. What asks
  something runs in a terminal: setting a backup or a Hub up, joining, choosing between two values.
- **[Companion](companion.md)** opens to its switch and the address for your phone or tablet (Enter or `c` copies it).
- **Region** sets how dates and times are written, and the week's first day. The language stays.
- **Where you were:** after a restart, an update or a crash Settings opens on the same page, setting and search, scrolled as it was. Closed by you it opens on the same page, from its top.

## Arrange displays

Displays › **Arrange displays** (or `nightdrive displays`) is a picture of your screens to drag where they stand, with the
picked one's resolution, scale and refresh rate beside it. What it does: [Displays](top-bar.md#displays).

- **← → ↑ ↓** move the picked screen, **Tab** picks another, `m` makes it the main one and `a` puts a phone or tablet away.
- **`j` `k`** go through its resolutions, scales and refresh rates, and Enter uses one.

## Finding a setting

- **Search** (`/` or ⌘F) finds a setting by its name or by what it is about: *wallpaper* finds Background, *ssh* finds
  Remote login. Enter opens its page with the setting picked, Enter again opens the setting.
- **What this computer doesn't have** isn't listed: Battery and Screen brightness on a desktop, Tailscale before it is installed.

The keys are the ones [every app has](app-keys.md); `?` shows them.

## From a terminal

| Command | What it does |
|---|---|
| `settings` | Opens the window, or brings it forward |
| `settings sound` | Opens it at a page |
| `settings night-light` | Opens it at a page with that setting picked |
| `settings arrange-displays eDP-1` | Opens Arrange displays, with that screen picked |
| `settings claude-access mail` | Opens Claude's access at an area; `mail details` opens its details |
| `settings list` | The pages and settings by these names; `settings --json` for scripts |

`nightdrive settings` is another command: it reads and writes the [shared settings](sync.md)' files.

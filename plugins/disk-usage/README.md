# Disk Usage

What takes up the space on your disk, folder by folder, biggest first: a bar shows how the folder on show splits, and a click takes you into the part that matters. Clean up empties what is safe to: the Trash, thumbnails, and the caches apps make again by themselves.

![Disk Usage on a home folder](disk-usage.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Disk Usage's keys |
| ↑ ↓ or `j` `k` | Move in the list |
| `Enter` → or `l` | Open the folder (on a file: show it in Files) |
| ← `h` ⌫ or `Esc` | Up a folder; at the top of the scan ← and `h` go to the sidebar, where ↑ ↓ `j` `k` move, `Enter` → `l` `o` open the place picked and ← `h` `Esc` come back |
| `Tab` ⇧Tab | Between the sidebar and the list |
| Mouse back, forward, or two fingers sideways on the touchpad | Up a folder; down again into the one you came up from |
| `gg` `G`, Home End | First, last |
| `o` | Show in Files |
| `c` or ⌘C | Copy the path |
| `d`, `Delete` or ⌘⌫ | Move to the Trash, after asking |
| `1`–`9` or Ctrl+↑ Ctrl+↓ | A place in the sidebar |
| ⌘O | Choose a folder |
| ⌘R | Scan again |
| ⌘⇧⌫ | Clean up |
| ⌘B | Hide or show the sidebar |

- The sidebar has your home folder, the system disk (This computer), mounted disks and the folders you chose. Each place opens on its last scan at once; ⌘R scans it again.
- Sizes are the space on the disk, as `du` counts it: a file with hard links counts once, and another disk mounted inside a folder is left out. On the system disk, folders that aren't yours can't be read and are left out too (the line at the foot counts them).
- The five biggest entries have a colour of their own, in the bar and the list; the rest share a grey one. The smallest entries of a big place are folded into one row, *N smaller items*, and opening a folder made mostly of them looks closer at it.
- Move to the Trash frees the space only once the Trash is emptied: Clean up does it.
- Clean up lists what it can empty, with the size of each, ticked: the Trash (on every disk), thumbnails, browsers' caches (theirs in Flatpak too), downloaded packages (pip, uv, npm, Yarn, Cargo, Go) and shader caches. Untick what you want to keep, then `Enter`. It never touches anything else in `~/.cache`, where some apps keep what isn't a cache (offline music, Python environments).
- **Where you were:** after a restart, an update or a crash Disk Usage opens on the same place, folder and entry, from its last scan. Closed by you it opens at the top of the same place.

## In a terminal

| Command | What it does |
| --- | --- |
| `disk-usage` | Opens Disk Usage, or brings it forward |
| `disk-usage FOLDER` | Opens it on FOLDER |
| `disk-usage top [FOLDER] [N]` | The N biggest entries of FOLDER (your home folder, 20) |
| `disk-usage places [--json]` | The sidebar's places, with each disk's size and free space |
| `disk-usage clean [--json]` | What Clean up can free, a line each |
| `disk-usage clean ID…` | Empties these (`clean` names them), or `all` |
| `disk-usage cleanup` | Opens Clean up in the window |
| `disk-usage install`, `uninstall` | Disk Usage among your apps, or out of them |
| `disk-usage restart`, `quit`, `log` | After a change to Disk Usage, and its QML errors |

A Clean up that freed space sends `disk.cleaned` on the signal bus (`freed`, `kinds`; [docs/signals.md](../../docs/signals.md)).

## Claude

Claude can tell how full your disks are, what takes the space in a folder and what Clean up could free
(Settings › Claude › Access › Disk usage). It looks only in the folders you let it use there (Apps and files), and
sees hidden folders such as `.cache` as one row. Clean up from Claude always asks on screen first, with each kind and
its size.

Needs: Python 3

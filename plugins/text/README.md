# Text

Text is a plain, quick editor that does more than it shows: several files open at once, side by side, and a config
file, a CSV or a script as much at home as a list. It opens at once from Files, a link or `text FILE`.

![Text: three files open, a deploy script shown and the others listed on the left](text.jpg)

## Using it

| Keys | |
| --- | --- |
| Ctrl `?` | Text's keys (`?` alone is a character to type) |
| ⌘O | Open files (the desktop's Open window: Files', unless `files picker off`) |
| ⌘N (n with no file open) | New untitled file, at once: where it goes is asked on its first ⌘S |
| ⌘S | Save; changed elsewhere meanwhile: keep yours |
| ⌘⇧W | Close the file (asks if it isn't saved) |
| Ctrl Tab, ⇧Ctrl Tab | The next, the previous open file |
| ⌘F, then ⏎ ⇧⏎ | Find in the file, the next, the previous (⌘G ⇧⌘G too); Esc back to the text |
| ⌘B | Show or hide the list of open files |
| ⌘Q | Quit, asking first about files that aren't saved |

- Files and links open text files here unless you chose another text editor in Launcher › Settings › Apps › Default apps (source code too, until you choose a code editor there). Several open files are listed on the left.
- It saves only on ⌘S, never by itself: a config file half written would be read at once by what watches it (Hyprland and the top bar reload on save).
- A file changed elsewhere (another editor, Claude, git) shows its new text at once. If you have unsaved changes in it, the bar says so: Keep mine writes yours over it, Take theirs drops yours.
- What isn't saved is kept as you write, at most a couple of seconds behind: after ⌘W (which closes without asking), a crash or a power cut the files open again with it, still unsaved, the next time Text opens. Saving the file, or answering Don't save, forgets it. One whose file is gone by then (moved, deleted, a drive that is away) opens as an untitled file with your text. An untitled file comes back untitled; an empty one closes without asking.
- **Where you were:** after a restart, an update or a crash Text opens the same files again, the same one shown, each with its cursor and scroll; only undo starts over. Closed by you it opens empty, or with what wasn't saved.
- Saving keeps what the file is: a link stays a link (the file it points at is written), a script stays executable, and a file with Windows line ends keeps them (one with both kinds is saved with what most of its lines have).
- It edits UTF-8 text up to 8 MB; anything else (binary, another encoding) is refused with the reason, not opened half-read.
- Each save sends `text.saved` on the signal bus (`path`, `name`, `lines`; [docs/signals.md](../../docs/signals.md)), never the text.

## Commands

| Command | |
| --- | --- |
| `text [FILE…]` | Open Text, with the files in it |
| `text install` | Text among the desktop's apps, and the text editor unless you chose one (`uninstall` takes it out) |
| `text restart`, `text quit`, `text log` | After a change to the app; quit at once, without asking (unsaved text comes back the next time); its log |

Needs: python3-gobject (the Open and New windows)

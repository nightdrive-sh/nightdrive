# Files

Nightdrive's file manager: fast, and run from the keyboard, with yazi's letters or the Mac's ⌘ keys. The picked file
shows at the right, and Space shows it big. Copy, paste and the trash are the desktop's, shared with your other apps.
And it opens every folder on the desktop (Hyper F, a folder another app opens, a browser's "Show in folder"), each in a
new window on the workspace you are on.

![Files: a folder of pictures as a grid, with the picked one's preview](files.jpg)

## Using it

| Keys | |
| --- | --- |
| `?` | Files' keys |
| ↑ ↓ or `j` `k` | Move in the list |
| → ⏎ or `l` `o` | Open: into a folder, a file in its app (a double click too; ⌘O); on an archive ⏎ and `o` extract it (⌘O opens it), → and `l` look into it |
| → or `l` on an archive | Into it as a read-only folder (zip, tar, tar.gz, tar.xz…): its folders, the preview and Space work, ← goes back out. `c` there and `p` in a folder take out only what was marked, else the picked one; what would change it (trash, rename, paste, compress) says it can't |
| ⏎ on a program | Asks first, every time: Run, Run in Terminal (⌘⏎) or Cancel. A program (an ELF, an AppImage, a script with `#!` and its execute bit) runs in its own folder and stays when Files closes. One that came without its execute bit, as a download does, offers Make Executable and Run. A file no app opens says so, with Open with… and, where one is known, the app to install (LibreOffice Calc for an .xlsx): an archive's app (a file manager for a zip) never takes a document that is a zip inside |
| `O` | Open with: the apps for the file's type, its default first, in a menu at the file; type to find any other app. ⏎ opens the file (or the marked ones) in it, ⌘⏎ also makes it the default for every file of the type. An app that opens a window for each file takes at most 20 |
| ← ⌫ or `h` | Up a folder. At the top of a place, the folder a sidebar row is for (and /, the trash), `h` and ← go to the sidebar instead; ⌫ and ⌥↑ always go up |
| `gg` `G`, Home End | First, last |
| ⌥ + a letter | The first name starting with it, and again the next one; letters typed quickly one after another are a longer start (⌥`r` `e` `p`: Report). In the filter's field ⌥ types its characters |
| ⌥← ⌥→ (⌃⌘← ⌃⌘→) | Back, forward |
| Mouse back, forward, or two fingers sideways on the touchpad | Back, forward, as ⌥← ⌥→ |
| `~` `gh` `gd` | Home, home, Downloads |
| ⌘L | Go to a folder by its path |
| ⌘K | Go to a place in the sidebar (a folder, a bookmark, a disk, the trash) or a folder this window was in lately: type a few letters of its name, ⏎ |
| Space | The big preview, over the whole screen Files is on: a picture (never larger than its own size; the wheel zooms in where the pointer is, a drag moves it, a double click fits it again), a PDF (← → turn its pages, each drawn as you come to it, its number in the corner) or a text, and a sound or a video plays at once (`p` pauses, ← → 5 s back or on, a click or drag on its bar goes there; a video needs Qt Multimedia, `qt6-qtmultimedia`, which `nightdrive update` installs, else it shows its frame); ↑ ↓ go through the files, Space, Esc or a click beside it closes it, and the sound stops with it |
| `i` | The preview at the right (a narrow window leaves it out); a sound or a video has a player there, its play button (or a click on the video) plays it |
| `I` or ⌘I | Info on the picked file or folder: its kind, size (a folder's is counted for up to 2 s), where it is, when it changed, its owner and group, and who may read, write and run it. A file of your own has an Executable switch (Space), as `chmod +x` gives, with Undo; the rest of the permissions are only shown |
| `/` or ⌘F | Filter by name as you type: ⏎ back to the list with it kept, Esc shows all again |
| `f`, or Tab in the filter | Search all of home by name; Tab again searches the text in home's files, and Tab once more is this folder again. ⌘F again or a click on the scope at the field's end does the same. Outside home (a USB stick) it searches the folder and every one below it. Each file shows the folder it is in, ← goes there |
| `F` | Search the text in home's files (ripgrep): each file shows its first line with the words (its number before it) and how many more lines have them |
| `t` | Thumbnails in a grid, then columns, then the list again (also the button in the header). Each folder keeps its list or grid; a new one is a list. In the grid `h` `j` `k` `l` and the arrows move in all four ways (`h` ← at a line's first tile go up, as in the list), ⏎ opens and ⌫ goes up |
| `t` `t` from the list: columns | As yazi has them: the folder above, this one, and the picked folder's files or the file's preview. How many folders above show depends only on the window's width (none in a narrow one, up to three in a wide one), so nothing moves as you go. ← → or `h` `l` from column to column; the keys act in the middle one. They stay in the window until `t` (not kept for the next one); a search's results and the trash show as the list. A double click opens a row in any column. An archive looked into shows its folders as columns too |
| `+` `-` | Larger or smaller thumbnails in the grid (96, 128 or 192 px), the same in every folder |
| `.` | Hidden files (⌘⇧. too) |
| `S` `,` | Sort by name, time, size or type; the other way round (a click on a column's title too) |
| `s` | Mark the file and go on to the next; ⇧↑ ⇧↓ mark on the way, ⌘A marks all, Esc or a click on the free space beside the files or under the sidebar's places unmarks. With the mouse Ctrl-click (the Control key: ⌘-click moves the window) marks one, ⇧-click the files from the one last clicked or picked to it (in place of the marks before), ⌘⇧-click adds them; in a filter or a search only the files shown |
| `c` `x` `v` (or `p`), ⌘C ⌘X ⌘V | Copy, cut, paste here: the marked files, else the picked one. A copy pastes as the files in a file browser, as their paths (one a line) in a terminal or a text field, and as attachments in Mail |
| `d` or Delete | To the trash, after asking: the question names the files (a few, then how many more); ⏎ moves them, Esc or any letter typed keeps them. ⌘, has when it asks |
| ⌘⌫ | To the trash at once, as Finder does (Undo or ⌘Z brings them back); still asks about home's own folders and the sidebar's, and about all with Always in ⌘, |
| `r` or F2 | Rename (the name without its ending is picked) |
| `n` or `a` | A new file; a name ending in `/` makes a folder (⌘⇧N: a folder) |
| `z` | Compress the marked files, else the picked one, into an archive here: its name and format (zip, tar.gz, tar.xz, tar; ↑ ↓ change it) |
| `m` | Mail the marked files, else the picked one: a new message in Mail with them attached (or the message being written takes them), at most 100. Folders can't go: compress them first |
| ⌘P | Print the marked files, else the picked one (also Print in the preview): the printer, from those on this network with its default picked, the copies (↑ ↓ count them), the pages of one file and two-sided where the printer can. PDFs, pictures and texts print as they are (a GIF, BMP, WebP, HEIC or AVIF as a PNG), Office documents through LibreOffice when it is installed; folders and what isn't a document are left out. (docs/printing.md) |
| `e` or ⏎ | Extract the picked archive (zip, tar, tar.gz, tar.bz2, tar.xz) beside it |
| `V` | Previous versions of the picked file or folder, from the backup ([below](#previous-versions)) |
| ⌘Z | Undo the last change (also Undo in the message at the top) |
| `b` | Bookmark the picked folder (with a file picked, the one you're in), or take it away |
| `Tab` ⇧Tab | Keys between the sidebar and the list. In the sidebar ↑ ↓ `j` `k` move (`gg` `G` Home End: first, last), ⏎ → `l` `o` go there, Esc ← `h` back to the list |
| `1`–`9` | The sidebar's places by their order, from the list or the sidebar (digits typed in the filter stay text) |
| Ctrl ↑ ↓ | The place before or after the one you are in (a disk not mounted is passed by) |
| ⌘N | A new window, in the same folder |
| `T` | A terminal in the folder on show (the one chosen in Settings › Apps › Default apps); in an archive, the folder it is in |
| ⌘B ⌘R | Hide the sidebar, read the folder again |
| Right-click, a finger held still, Menu or ⇧F10 | A menu of what the keys do, each row with its key: on a file or folder Open, Open With…, Quick Look, Copy, Cut, Rename, Compress, Mail, Print, Bookmark, Copy Path, Previous Versions, Get Info, Move to Trash (only those that apply; on a marked one it acts on all the marked, on another it picks that one alone); on the free space under the rows or between tiles New File, New Folder, Paste, Previous Versions (the folder's), Open Terminal Here, the order and Hidden Files. In another app's Open or Save window, only New Folder; on a part of the path at the top Copy Path (that folder's whole path), Open Terminal Here and Bookmark |
| ⌘, | Settings (also the gear on the sidebar's title): *Row height*, Normal or Compact, which shows more files at once; whether moving to the trash asks first |
| ⌘J | Claude beside the files (also the robot at the top right); again, hides it ([below](#claude-beside-the-files)) |

- **The sidebar:** your places and bookmarks, USB sticks, network drives and the trash; drag a folder in to keep it there.
- **The desktop's clipboard:** files copied here paste into a mail, a chat or a browser.
- **Drag and drop** between Files and other apps, onto a folder or the sidebar.
- **Nothing written over:** a copy, move or extract never replaces a file, and Undo takes it back.
- **Archives** open like folders, and extract with nothing landing outside them.
- **Search home** by name or by the text in the files, always up to date.
- **Thumbnails and previews** of pictures (an iPhone's HEIC too), PDFs, videos, 3D models and G-code.
- **The trash** is the desktop's, and `u` puts files back where they were.

## Claude beside the files

⌘J, or the robot at the top right, opens Claude beside the files: "what is in this PDF?", "which of these is the newest contract?", "find last summer's receipts", "tidy Downloads into folders", "name these pictures by date". The folder open, the files marked (else the one the cursor is on, named but not attached) and the one in Quick Look go with each message: the line over the field says which.

![Claude's proposal to tidy Downloads, and its card](files-claude.jpg)

- **It proposes, you accept:** moves, renames, new folders and the trash come as a card of changes, each yours to accept or drop.
- **Pictures converted** (HEIC to JPG) by Files itself, never a command.
- **Undo** takes every change back; nothing is written over or deleted for good.
- **Only your folders:** it reads in *Folders Claude can use*, never keys or passwords, and can't write, send or run anything.

## Previous versions

With [backup](../../docs/backup.md) set up, `V` or Previous Versions… in the right-click menu lists the backups that
hold a file or folder, newest first, only those where it differs. They are read from the repository, so a far one takes
a while: the first show at once, and Esc stops. Until then the menu has no row for it.

- Space looks at a version, ⏎ restores it beside the present one with its date in the name (`budget (2026-12-12 21.11).md`). Nothing is written over.
- ⌘⏎ (Replace…) puts it in the present one's place after asking. That one goes to the trash, and Undo trades them back.
- **A deleted file**: open the versions of the folder it was in (right-click its free space), → into one. What isn't there now comes first, and ⏎ puts it back.
- A path the backup leaves out says why.

## Open and Save

Files is the apps' Open and Save window, in place of GTK's, from the first login after it is installed. `files picker
off` gives GTK's back, as does Settings › Apps › Default apps; `on` brings Files' again and `status` says which it is.

It is Files as it is, keys, sidebar and preview, with a bar at the foot: Save's name (picked without its
ending; a name that is there asks before replacing it, a folder's name goes into it), the app's file types (⌘T, or the
button; a new type changes the name's ending), Cancel (Esc) and the app's button (⏎; in the list too, while no row is
picked: on a picked folder ⏎ goes into it, on a file Save takes its name).
An app that saves several files at once names them itself and asks only for the folder: names that are there already ask too.

Open takes the marked files, else
the picked one, or a folder when the app asks for one.
It floats over the app that asked, which waits for it; a click on
another window or screen takes the keyboard there, and a click back on the picker carries on where it was.

- **Which apps:** Brave, Chromium and Flatpak apps, and while it is on GTK apps and Firefox too; Qt apps and LibreOffice draw their own.
- **A save never hangs:** when Files' window doesn't come up in 5 s, or closes without an answer, GTK's opens with the same request.
- **On every machine:** the choice, on or off, goes along with [`nightdrive sync`](../../docs/sync.md).
- **From the next login:** an install, an update, a sync or Settings never stops your screen sharing. `files picker on` in a terminal takes it into use at once: it restarts the desktop's portal, which stops screen sharing, and asks first.

## The earlier file manager

GNOME's file manager stays installed as Files (Nautilus), out of the Launcher's Apps list: a search for "files" or
"nautilus" finds it after Files.

## Details

- **The sidebar** has two groups of folders, then the disks and the trash. The first is Files' own, home's folders to start with (`~/.config/nightdrive/files/places.json`); the second, the bookmarks, are GTK's (`~/.config/gtk-3.0/bookmarks`), the same the apps' Open dialogs list: a quick place for a project's folders. A new window opens in its first folder that is there (Downloads, if you drag it above Home).
- **Keeping a folder in the sidebar:** drag a folder from the list, another window or another app between two rows, and it is kept there (a line shows where); on the free space below, or on “Drop here to bookmark it”, it becomes the last bookmark. The folder itself doesn't move on the disk, and Undo takes it out again. Drag a row to another place in its group or into the other one; its ✕ takes it out (with Undo).
- **The sidebar's disks:** a USB stick shows when it is plugged in, mounts as you pick it and has an eject button. A code folder right in home (`~/Projects`, `~/Code`, `~/src` …) shows with its own icon, and so does a cloud service's sync folder (`~/Jotta`, `~/Dropbox`, `~/Nextcloud` …).
- **Network drives** (the Network Drives plugin) come after the disks, an ssh one (a Storage Box) with a server and an rclone remote with a cloud: eject disconnects one, and one not connected connects as you pick it. What is copied to one is on this disk first and goes up in the background: after the copy a row says how many files the drive has still to upload (all that wait, not only yours), and a message when all are there.
- **Copying a folder to a network drive:** the folder shows there at once and fills up file by file, each one only when it is whole; Stop takes away what was copied. When all are there, a move removes the original; if any is missing, Files says how many and the original stays. A folder still uploading can't be renamed, moved or trashed until it is done.
- **A network drive that doesn't answer** (busy, or its server gone) holds up only its own folders: they say “Waiting for …” until it does, and the rest of Files goes on.
- **The clipboard** is the desktop's: files copied here paste into a mail, a chat or a browser, and files copied in other file managers paste here. A cut moves the files once pasted. Files' windows share one cut and the settings; an app's Open or Save window has the same settings, and ⌘, there changes them for both.
- **Dragging:** drag files out of the list into another app, or onto a folder in the list, the sidebar (the middle of its row, which lights up) or the path at the top; from Files itself they are moved, or copied with ⌥ held as you let go or onto another disk (a USB stick, a network drive); a label by the pointer says Move or Copy. From another app they are copied. Dropped on Trash, they go there. The window may be closed (⌘W) in the middle of a drag, to see what is under it: the files stay on the pointer until you let go.
- **A copy or move** never writes over a file: a name already there gets " (2)". One of over two seconds has a row at the sidebar's foot (a line at the bottom of a narrow window): how far it is, about how long is left and ✕ to stop that one; a click shows the file it is at, its speed and where to. Each file or folder gets its name only once copied whole (until then it is a hidden `.NAME….part`), so one cut short never looks finished. One that fails is removed, and Undo takes back those done before it.
- **It goes on without its window:** a copy, move (its Undo too), compress, extract, restored version or conversion runs to its end if you close Files. Every Files window shows its row, with ✕ to stop it. One that ended while Files was closed is told by the next window within a day, with Undo, and a failure by a notification too. One cut short (a power cut) is told as such. An Undo you stop has an Undo of its own, which moves back the rest.
- **Extracting:** an archive with one thing at its top extracts as that file or folder, one with several into a folder of the archive's name. Paths that would land outside it (`..`, `/etc/…`) and links pointing out (followed through the archive's other links too) are left out, and the message says how many.
- **A damaged archive** (a tar.gz whose checksum fails) is refused and leaves nothing. Nothing is written over: a name taken gets " (2)". Both show how far they are at the sidebar's foot, with ✕ to stop, and Undo trashes what they made. The same rules hold for what `c` and `p` take out of an archive looked into.
- **An archive opened from another app** (a browser's Open, `xdg-open`, `gio open`) extracts the same way, in a new Files window with Undo: Files is the default of zip and tar types while it is installed (`files extract FILE`). A default you chose for them stays; `files disable` takes Files' away.
- **Looking into an archive** unpacks nothing: a zip lists at once, a compressed tar is read from start to end the first time (a big one shows how far), and its listing is kept in `~/.cache/nightdrive/files/archives`, so the next look is at once. A file previewed is taken out on its own into a temporary place that goes when you leave the archive.
- **The search of home** is fd's, always up to date: what it leaves out stays out (hidden files unless `.` shows them, `.git`, and what a `.gitignore`, `.ignore` or `.fdignore` excludes), and so do other disks under the folder. It stops at 2000 files: type more to narrow it. The search in the text is ripgrep's, by the same rules, and leaves out binary files (PDFs, pictures, Office documents).
- **The grid's thumbnails** (pictures, a PDF's first page, a video's frame, a 3D model's or G-code's picture) are kept where the other apps keep theirs (`~/.cache/thumbnails`), so each is drawn once and shared with them. Video frames need ffmpeg.
- **HEIC and HEIF** (an iPhone's photos), AVIF, WebP and TIFF show in the previews and the grid, turned as the camera says. Files draws each once into `~/.cache/nightdrive/files/peek` (a 12-megapixel HEIC takes about a second) with glycin's readers (`glycin-loaders`, and `libheif-ffmpeg` for HEIC), which `nightdrive update` installs. One that can't be read says so.
- **3D models** (3MF and STL) show a picture in the previews and the grid: a 3MF's own thumbnail, the one its slicer saved in it, else a grey still of the model drawn by Forge's renderer. The still needs numpy (`python3-numpy`, which Forge's install brings); a model too big to draw in 25 s, or broken, keeps its icon.
- **G-code** (`.gcode`, `.gco`) shows the thumbnail its slicer put in it (PrusaSlicer, OrcaSlicer, Bambu Studio, Cura, Creality Print), else its toolpath drawn from the front (needs numpy too), and the preview's lines give the print time, filament and layer height the slicer wrote. One too big to draw in 25 s shows its text.
- **The trash** is the desktop's, the one other file managers and `gio trash` use (a USB stick's stays on the stick, and so does a network drive's mounted in home).
- **Deleting:** `d`, the menu and a drop on Trash ask before anything goes to it, ⌘⌫ doesn't (Undo brings it back). *Ask before moving to the trash* in Settings (⌘,) changes that: Always (⌘⌫ too), Except ⌘⌫, or Never (`d` in another app's Open or Save window still asks). Whichever it is, Files asks, and says so, when home's own folders (Documents…), the sidebar's or home's hidden ones (`.config`…) are among them; home itself, the folders above it and the trash never go.
- **In the trash,** `u` puts the picked files back where they were, `d` deletes them for good after asking, and ⌘⇧⌫ or Empty empties it; what can't be deleted (no permission) stays, and the message says which.
- **Where you were:** after a restart, an update or a crash Files opens every window again, in its folder with its file picked, scrolled as it was. When you close the last one, the next opens at its place in the sidebar. A folder gone meanwhile leaves the one it was in.

### Claude's proposals

- **The card:** Claude reads and proposes. Moves, renames, new folders, the trash and pictures converted come as a card that lists each change, from → to, as the disk has it: ✓ makes one, ✕ drops it, *Accept all* and *Drop all*. ⇧Tab in the field goes to the card: ↑ ↓ a change, `Enter` accepts it, `d` drops it, ← → the buttons, `Esc` back. Ask for another plan and it takes the card's place.
- **What an accept made** (a folder, a file moved, renamed or converted) is a card in the conversation, with its folder, kind and size; a click shows it in its folder (a folder opens). More than six are their folders instead.
- **Converting pictures:** "Convert these to JPG and trash the HEICs": Claude proposes the conversion, and Files makes it itself, never a command. HEIC, HEIF, AVIF, WebP, TIFF and PNG become JPG (quality 92) or PNG beside the original, upright, with its EXIF date and modified time; smaller only when you ask ("at most 2048 px").
- **What a conversion leaves alone:** a name already taken is skipped and the card says so, and a TIFF of several pages or an animated picture is left as it is.
- **The originals:** an original goes to the trash only once its new file is written and opens. A bar on the card shows how far; ✕ on its row at the sidebar's foot ends it between pictures, and a picture that fails is named while the rest go on.
- **Undo:** accepted changes are Files' own: Undo in the message (⌘Z) takes them back, all of them (converted pictures are removed, unless you changed one since, and their originals come back from the trash). Nothing is written over: a name taken meanwhile, or a file changed, moved or replaced since the proposal, is left alone and the card says why. Nothing is deleted for good, only put in the trash.
- **Access:** Settings › Claude › Access › Apps and files applies: Claude reads and changes only in *Folders Claude can use*. A file you mark, or open in Quick Look, outside them goes with your message as an attachment would: Claude may read it, nothing beside it, and proposes no change there; the line over the field says so. With Delete at No it proposes no trash; with Read at No the panel only says so.
- **Never read,** selected or not: hidden files, and keys and passwords by their name (`.env`, `id_ed25519`, a `.pem` or `.kdbx`, `passwords.txt`…) or by what they start with. One message reads at most 30 files and 300 000 characters (a file's first 40 000; a PDF's first 40 pages); the next message reads more.
- **No tools that act:** a file's name and text can be anyone's, so Claude has no tool that writes, sends mail, runs commands or opens the web, and its links are plain text. It reads text, PDF, ODT and DOCX, and a picture's date (exiv2).
- **The conversation:** there is one for every Files window, kept when you close Files; ⋯ › New conversation starts over. It needs [Claude Code](../../docs/claude.md). Hyper Space over Files still offers the selected files to Ask Claude.
- **A picture:** paste one with ⌘V (a screenshot) or drop one on Claude, and it goes with your message ([more](../../docs/claude.md#claude-beside-an-apps-own-work)).

### The Open and Save window

- **Which apps:** those that ask the desktop's portal get it: Brave and Chromium, Flatpak apps. While it is on, apps started from then on ask it too: GTK 4 (zenity: Nightdrive's own pickers, Ferry) through `GDK_DEBUG=portals`, GTK 3 and Firefox through `GTK_USE_PORTAL=1`; apps already open keep GTK's until they start again, the launcher's until a new login. Qt apps and LibreOffice draw their own.
- **At once, by hand:** `on` before the login that takes it into use, and `remove`, start the desktop's portal (xdg-desktop-portal) again, which cuts what is open on it: screen sharing stops, and Lan Mouse gives the mouse and keyboard back. They list those apps first and ask (`--yes` to go ahead without a terminal). Otherwise `off` and `on` are instant: when off, Files' backend hands each request to GTK's window.
- **How it is installed:** it is a folder of the user's (`~/.local/share/nightdrive/portals`), named to xdg-desktop-portal by a drop-in of its unit. They are looked over at each login and update, so a portal package installed later is found; another desktop (Plasma) keeps its own choices. `remove` takes them away and counts as off. `lib/portal-try` tries it first on a portal of its own, leaving the desktop's as it is.
- **Your own portal configuration:** a `FileChooser=` line in `~/.config/xdg-desktop-portal` keeps its window until you say `files picker on`.
- **A portal that doesn't work with it** at a login is put back as it was within about a minute, and apps have GTK's window. `files picker status` says so. It is tried again once the portal's packages or Nightdrive's part change, or with `files picker on`.

## In a terminal

    files                        # a new window, in the sidebar's first folder
    files ~/Projects             # a folder in a new window; a file shows in its folder, picked
    files enable                 # Files opens folders for the desktop (the installer runs it)
    files disable                # folders open in the desktop's earlier file manager again
    files picker off             # GTK's Open and Save window in the apps (on: Files' again; remove; status [--json])
    files pick --folder ~/Projects/  # Files' Open window for a script: the picked paths out, one a line (exit 1 cancelled,
                                 # 2 no window); a path without the / is shown picked; --multiple, --title, --accept, --json

A copy or move that took 5 seconds or more sends `files.transfer.done` on the signal bus (`op`, `to`, `count`, `ok`; [docs/signals.md](../../docs/signals.md)), so a rule can tell you when the copy to the NAS is done. Moving files to the trash sends `files.trashed` (`count`, `names`, `folder`).

Needs: nothing to set up (Python, GObject, GdkPixbuf, wl-clipboard, poppler-utils, fd-find and ripgrep, which its installer adds)

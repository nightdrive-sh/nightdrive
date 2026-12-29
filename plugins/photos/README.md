# Photos

Your photos in `~/Pictures`, by the day each was taken. The folders are the real ones on the disk, so Files and every other program see the same library.

![Photos: the timeline, a winter's days side by side in their photos' own shapes, the folders at the left and the months as bars at the right](photos.jpg)

## The window

- **Timeline:** each photo in its own shape, under its day. `⌘−`, a pinch or the slider at the top right makes the same photos smaller, and the headings go from days to months to years. A click picks a photo, a double click opens it.
- **The months** are bars at the right edge, higher the more photos they have. Point at them for a month and its picture; click or drag to go there.
- **The sidebar** has the timeline, your folders, `Screenshots`, `Wallpapers` and Trash. A folder shows the photos in the folders in it too; the arrow beside it unfolds them.
- **A photo open** fills the window. Pinch, ⌘ and the wheel or `z` zoom in it, a drag moves it, and two fingers sideways go to the next one. `i` shows when it was taken, the camera, its size and its folder.
- **Where you were:** after a restart, an update or a crash Photos opens on the same folder, scroll and open photo. Closed by you it opens on the same folder, from its top.
- **A right click** on a photo or a folder (or a finger held on a folder) has what can be done to it. `s`, a ctrl click or a shift click marks several photos, and what you do is then done to them all. Nearly everything can be undone (`⌘Z`).

| Keys | |
| --- | --- |
| `⌘R` | Download from [iCloud](#photos-from-icloud) now, and upload what is new to Photos Cloud |
| `?`, `⌘,` | Photos' keys, and its settings |
| Arrows or `h` `j` `k` `l` | The photo that way; ← from the first one goes to the sidebar. With a photo open, the one before or after |
| `Enter`, `Space` or `o` | Open the photo; `Enter`, `Space` or `Esc` goes back |
| `+` `−` (⌘ too) | Larger or smaller photos; with one open, zoom |
| `z`, ⌘0 | With a photo open: pixel for pixel, and the whole photo again |
| `i` | The photo's info |
| `s`, ⇧↑ ⇧↓, ⌘A | Mark photos |
| `m` | Move to a folder: type to find one, or a new name |
| `d` | To Trash; in Trash, delete for good (asks first) |
| `u` | In Trash: put back where it was |
| `⌘C` | Copy, to paste as files |
| `n` | New folder |
| `⌘⇧⌫` | Empty Screenshots (into Trash) or Trash (asks first) |
| `⌘Z` | Undo |
| `⇧F10` | The right click's menu |
| `PgUp` `PgDn`, `Home` `End` or `gg` ⇧G | A page, and the first and last photo |
| `Space` in the sidebar | Unfold a folder |

The rest are [every app's](../../docs/app-keys.md). Install it from Launcher › System › Install or with `nightdrive apps install photos`; it opens from the launcher or with `photos open`.

## Moving and deleting

- **Folders:** drag photos onto a folder in the sidebar, or press `m`. The files move on the disk too. `n` or the `+` beside *Folders* makes a new one. One with the same name there already is never written over: the photo that comes gets a number.
- **Hide from the Timeline**, in a folder's right click, keeps its photos off the timeline; the folder stays in the sidebar.
- **Wallpapers** takes a copy, so the photo stays where it is, and the copy is one of the desktop's wallpapers to choose from. A HEIC or a TIFF becomes a JPEG there.
- **Trash** is Photos' own, a hidden folder in your library (`~/Pictures/.photos-trash`). Each photo knows where it came from, and is deleted for good after 30 days there, whether Photos is open or not (`nightdrive-photos-trash.timer`).
- **Screenshots** has *Empty*, which moves them all to Trash.

## The library

- The timeline has every photo in `~/Pictures` and its folders, newest first. `Screenshots` and `Wallpapers` are kept off it, as places of their own, and so are the folders you hide.
- A photo's date is the one its camera wrote (EXIF), else the file's.
- JPEG, PNG, HEIC, WebP, AVIF, GIF, TIFF and BMP. Videos aren't shown yet. HEIC from an iPhone needs `libheif-ffmpeg`, from RPM Fusion.
- Folders whose name starts with a dot are left out. A folder linked in from another disk is part of the library.
- The index and the thumbnails are in `~/.cache/nightdrive/photos`, and are made again if you delete them. Photos moves files but never changes what is in them.

## Photos from iCloud

Photos you take with your iPhone are downloaded to this computer automatically, without a Mac: to `iCloud/YEAR/MONTH` in your photos, where Photos shows them and Photos Cloud uploads them. Turn it on in Photos' settings, on the page *From iCloud* (`⌘,`, then `2`):

1. **On the iPhone**, Settings › your name › iCloud › *Access iCloud Data on the Web* has to be on.
2. **Sign in** with your Apple account and the code Apple shows on your devices, or sends to your phone. The first time installs [icloudpd](https://github.com/icloud-photos-downloader/icloud_photos_downloader), by which iCloud is read.
3. **Choose which photos:** all, those added to iCloud since a date, or only new ones. Photos first counts them and says how much space they need and how much you have.

From then on:

- **New photos** are looked for every 30 minutes (`photos icloud every 15` or `60` for another time), whether Photos is open or not (`nightdrive-photos-icloud.timer`), and when you open Photos. They wait while this computer is offline or the network is metered (`⌘R` downloads them anyway).
- **`⌘R`** downloads them at once, and then uploads what is new to Photos Cloud. Without photos from iCloud it only uploads.
- **What was downloaded** goes to Photos Cloud at once, when automatic uploads are on.
- **What you have already** from iCloud, brought by another tool too, isn't downloaded beside itself. When only its picture can tell whether an edit is the one you have, it is downloaded and compared first, and kept if it is another (`--dry-run` marks these) or if yours is only in Photos Cloud.
- **iCloud is only read.** Nothing there is changed or deleted, and what you delete there stays here.
- **Each photo is downloaded once.** One you delete or move here isn't downloaded again, nor is one that is here already.
- **Edits:** a photo edited on the phone within 30 days of being added comes as `IMG_1_edited` beside the original. A Live Photo's video comes too.
- **Apple asks to sign in again** every few months. A notification says so once, and its *Sign In* opens the window for it. When nothing could be downloaded for a day, another says why. [Rules](../../docs/signals.md) can use the same (`photos.icloud.signin`, `.error`). The sidebar has a row for it while something is wrong or photos are on their way.
- **The password** goes to Apple only and isn't saved. The session that stays on this computer opens your iCloud data, so only you can read it and [Backup](../../docs/backup.md) leaves it out. *Sign Out* removes it.

Not downloaded: shared albums and hidden photos (the Shared Library is). With **Advanced Data Protection** it hasn't been tried, and may not work. Accounts that sign in with security keys can't be used. One computer downloads: one that [only looks](#on-another-computer) at another's library can't.

## Photos Cloud

The library's full copy in a place you choose: a Storage Box, S3, Google Drive or any other [rclone](https://rclone.org) remote, in the same folders as in `~/Pictures`. Nothing is removed from this computer unless you turn that on. It needs rclone: `sudo dnf install rclone`.

Set it up in Photos' settings, on the page *Photos Cloud* (`⌘,` or the gear by the sidebar's title):

- **A Hetzner Storage Box** step by step: what to turn on in Hetzner Console, then its user name and password. Best is a sub-account for the photos alone. The password is kept in rclone's own settings (`~/.config/rclone/rclone.conf`).
- **Any other place** is made with `rclone config` in a terminal, and is then listed there.

From then on:

- **New photos are uploaded automatically**, looked for every 15 minutes, whether Photos is open or not (`nightdrive-photos-cloud.timer`). They wait while this computer is offline or the network is metered (*Upload Now* uploads them all the same).
- **Settings' first page**, *Overview*, says how iCloud, the cloud and this computer stand, and how much is where.
- **The sidebar's last row** says how it stands. Click it for the details: how much is where, what couldn't be uploaded and why, *Upload Now* and *Check the Cloud*, which compares every file there with what was uploaded.
- **A notification** comes only when the cloud is full, when photos haven't been uploaded for a day, or when a file there isn't as it was uploaded. [Rules](../../docs/signals.md) can use the same (`photos.cloud.full`, `.error`, `.mismatch`).
- **Everything goes**, videos and raw files too, though the timeline doesn't show them. Hidden folders don't.
- **Each file is checked** by its checksum, read back from the remote, before it counts as uploaded. A server that counts checksums itself (SFTP, Google Drive) answers with it; from others (S3) the file is downloaded again for the check.
- **A move or a rename** here is done in the cloud too, without uploading the photo again.
- **What you delete or change** isn't lost at once: the cloud's old copy goes to `.nightdrive-cloud/trash/DAY/` there, for 30 days. While a photo is in Photos' Trash, the cloud still has it, so a deleted one can be had back for 60 days in all.
- **Many gone at once** (50 or more, and over a tenth of the library) look like a disk that is away, so nothing is done about them until they are back or you say `photos cloud upload --deleted`. So with many whose content changed at once, as a broken program leaves them (`--changed`). An emptied file never takes a photo's place.
- **A disk mounted in the library** may be away. What was on it stays in the cloud then, and so does all else that has gone from here, as it may have been moved to that disk. When it is out of use for good: `photos cloud upload --forget-disk FOLDER`.
- **Nothing else may sync that folder.** Were it one that Nextcloud or Dropbox keeps in step with `~/Pictures`, what leaves this computer would be deleted there too. Photos Cloud stops when it sees that.
- **What Photos didn't put there** is never touched. A photo whose name is taken by such a file isn't uploaded, and `photos cloud` names it.
- **One computer writes**, the one that set it up, and one library. [Another computer](#on-another-computer) only looks at it. When you moved the library on this computer: `photos cloud setup REMOTE --moved`.
- **After a cut**, the next upload goes on where it was. When the record of what the cloud has (`~/.local/state/nightdrive/photos`) is lost, `photos cloud rebuild` makes it again from the cloud, the timeline of photos that are only there too. It also names the photos that are missing there or damaged: put one back in your photos if you find it elsewhere, or give up on it with `photos cloud forget`.
- **A cloud put back from a snapshot**, or an older copy of it, is noticed: `photos cloud rebuild`, and the next upload brings what is missing there.
- **A list of the photos and their small pictures** go there at the end of each upload (`.nightdrive-cloud/`, about 5 GB for 60 000 photos). By them another computer shows the library, and this one after its disk is lost.

### Free up space on this computer

*Free up space* in the settings, on the page *On This Computer*, keeps the oldest photos only in the cloud. You choose how much this computer may use, and see what stays and what goes before anything is removed. You can turn it on when everything is in the cloud and has been checked once (*Check the Cloud*).

- **At the end of each upload** the oldest originals leave this computer until the rest fit in the limit. The timeline has them as before, by their thumbnails, with a cloud on them. Files and other programs don't see them.
- **Opening one** downloads it, and so does `photos cloud fetch`. It stays at least a day, and is among the first to go when room is needed.
- **Keep on This Computer** is in a photo's right click. A kept photo stays also when you move or edit it, and counts towards the limit.
- **An original is removed** only after its copy in the cloud has been checked, right before. One that was uploaded less than a day ago, that has changed or that a program is writing to stays.
- **Videos and raw files** stay, as the timeline doesn't show them yet, but count towards the limit.
- **Not counted, and never removed:** Wallpapers, Photos' Trash, and folders linked in from another disk.
- **Moving, deleting and restoring** one that is only in the cloud needs neither the original nor the network: the timeline has it at once, and the cloud follows at the next upload. Its 30 days in Trash are the same. Until that upload, `photos cloud rebuild` finds it at its old place if the record is lost.
- **Copying one to Wallpapers** downloads it first, as the desktop shows only files on this computer.
- **A program that syncs photos into the library** may bring the removed ones back each time, as it finds their files missing. Tell it to bring only what is new: with [osxphotos](https://github.com/RhetTbull/osxphotos), `osxphotos export --update --only-new`.
- **To have them all here again:** `photos cloud free off`, then `photos cloud fetch --all`.

### On another computer

Set up the same place in Photos' settings there. As another computer writes it, this one only looks at it: *Details* says which one writes.

- **The timeline** has the cloud's photos beside the computer's own. What is new comes within 15 minutes, or with *Look for New Photos*.
- **Opening a photo** downloads it from the cloud. It stays in the cache (`~/.cache/nightdrive/photos`), at most 10 GB unless you change that on the page *On This Computer*, and never comes to `~/Pictures`. *Copy* and *Copy to Wallpapers* work on it too.
- **Nothing there can be changed** from this computer: its photos can't be moved or deleted, and this computer's own photos aren't uploaded.
- **Another photo of the same name** in this computer's `~/Pictures` shows in place of the cloud's. *Details* lists them.
- **When the computer that writes is out of use:** *Write It from Here…* in *Details*, or `photos cloud setup REMOTE --take-over`, then `photos cloud rebuild`. This computer's own photos are then uploaded too.
- **To stop:** *Stop…* on the settings' page *Photos Cloud*, or `photos cloud leave`.

### It isn't a backup

Once originals are only in the cloud, **that is their home and their only copy**. The cloud follows the library: what you delete or spoil goes from there too, after its days in the trash, and an account that is closed takes all of it. A second copy somewhere else is yours to arrange:

- **A disk at home**, now and then: `rclone copy box:Photos /run/media/you/Disk/Photos` brings what is new, and deletes nothing there.
- **Another provider:** `rclone copy box:Photos other:Photos` from any computer that has both.
- **[Backup](../../docs/backup.md)** has only the originals that are on this computer when it runs.
- **A Storage Box's own snapshots** (turn them on in Hetzner Console) bring back a mistake, not a lost box.

## In a terminal

| Command | What it does |
| --- | --- |
| `photos timeline` | Every photo by month (`--month 2026-12` one month, `--counts` only how many) |
| `photos folders` | The folders and how many photos each has |
| `photos folder NAME` | A folder's photos, those in the folders in it too |
| `photos info FILE` | When it was taken, its dimensions, size and camera |
| `photos sync` | Reads what is new and makes the missing thumbnails now, rather than in the background |
| `photos view FILE` | A file any program can show: the photo itself, or a JPEG or PNG copy of a HEIC, WebP, AVIF or TIFF |
| `photos trash FILE…` | To Trash; without a file, what is there and the days left |
| `photos restore NAME…` | Back from Trash; `photos delete NAME…` deletes it for good |
| `photos purge` | Deletes what has been in Trash for 30 days, as the timer does daily |
| `photos move --to FOLDER FILE…` | Into a folder (`.` for none; `--new` makes it) |
| `photos mkdir FOLDER`, `photos hide FOLDER`, `photos unhide FOLDER` | Make a folder; keep one off the timeline, and back |
| `photos wallpaper FILE…` | A copy to Wallpapers |
| `photos icloud` | How downloading from iCloud stands, and what couldn't be downloaded |
| `photos icloud signin`, `photos icloud signout` | Sign in to an Apple account; remove the session from this computer |
| `photos icloud setup --since DATE` | Which photos: those added to iCloud since that day (`--all` for all) |
| `photos icloud fetch` | Downloads what is new; `--dry-run` only lists it (with `--since` or `--all` before it is set up) |
| `photos icloud auto on\|off` | Whether new photos are downloaded automatically |
| `photos icloud every 15\|30\|60` | How often they are looked for, in minutes |
| `photos icloud start`, `photos icloud stop` | A download in the background, and its end |
| `photos icloud show` | Its settings in the window |
| `photos cloud` | How the copy in the cloud stands: what is there, what is still to be uploaded, and what is wrong |
| `photos cloud storage-box USER` | A Storage Box as an rclone remote, tried first; asks for the password (`--host HOST:PORT` for another server by SFTP) |
| `photos cloud remotes` | The remotes rclone has |
| `photos cloud setup REMOTE` | Where it is, an rclone remote and a folder in it (`box:Photos`); `--moved`, `--take-over`. Where another computer writes, this one only looks |
| `photos cloud refresh`, `photos cloud leave` | On a computer that only looks: see what is new there; stop looking |
| `photos cloud upload` | Uploads what is new, moves what has moved, and checks each by reading it back (`--deleted` when many have gone, `--changed` when many have changed) |
| `photos cloud auto on\|off` | Whether new photos are uploaded automatically |
| `photos cloud start upload` | The same as `upload`, `verify` or `rebuild`, in the background |
| `photos cloud show`, `photos settings` | The details, and the settings, in the window |
| `photos cloud verify` | Checks that every file in the cloud is as it was uploaded (`--download` compares the bytes too, not the server's checksum) |
| `photos cloud free on\|off` | Whether the oldest originals over the limit are only in the cloud (`--limit 200GB`); alone, frees up space now. On a computer that only looks, `--limit` is for the opened ones |
| `photos cloud fetch FILE…` | Originals from the cloud, here again (`--all` of them). On a computer that only looks, into the cache: prints where |
| `photos cloud keep FILE…`, `photos cloud unkeep FILE…` | Always on this computer, or not |
| `photos cloud forget FILE…` | Gives up on a photo that is missing from the cloud or damaged there, and isn't here |
| `photos cloud rebuild` | Makes the lost record of what the cloud has again; changes nothing there |
| `photos open` | The window (`photos quit` closes it, `photos log` shows what it says) |
| `photos watch` | Stays, and prints a line at each change in the library |

`--json` gives the answer as JSON; `--cached` answers from the index, without looking for new photos first. `PHOTOS_DIR` points the command at another folder.

Folders you hide are a list in `~/.config/nightdrive/settings/photos.json`, by their path in the library: `{"hidden": ["Shots", "Norway/Old"]}`.

Needs: python3-gobject, gdk-pixbuf2, glycin-loaders, libgexiv2; rclone for Photos Cloud (icloudpd for iCloud comes when you first sign in)

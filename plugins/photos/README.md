# Photos

Your photos in `~/Pictures`, by the day each was taken. The folders are the real ones on the disk, so Files and every other program see the same library.

![Photos: the timeline, a winter's days side by side in their photos' own shapes, the folders at the left and the months as bars at the right](photos.jpg)

A preview: it only shows your photos so far. Deleting, moving, hiding a folder and the trash are still to come.

## The window

- **Timeline:** each photo in its own shape, under its day. `⌘−`, a pinch or the slider at the top right makes the same photos smaller, and the headings go from days to months to years. A click picks a photo, a double click opens it.
- **The months** are bars at the right edge, higher the more photos they have. Point at them for a month and its picture; click or drag to go there.
- **The sidebar** has the timeline, your folders, `Screenshots`, `Wallpapers` and Trash (empty for now). A folder shows the photos in the folders in it too; the arrow beside it unfolds them.
- **A photo open** fills the window. Pinch, ⌘ and the wheel or `z` zoom in it, a drag moves it, and two fingers sideways go to the next one. `i` shows when it was taken, the camera, its size and its folder.

| Keys | |
| --- | --- |
| `?` | Photos' keys |
| Arrows or `h` `j` `k` `l` | The photo that way; ← from the first one goes to the sidebar. With a photo open, the one before or after |
| `Enter`, `Space` or `o` | Open the photo; `Enter`, `Space` or `Esc` goes back |
| `+` `−` (⌘ too) | Larger or smaller photos; with one open, zoom |
| `z`, ⌘0 | With a photo open: pixel for pixel, and the whole photo again |
| `i` | The photo's info |
| `PgUp` `PgDn`, `Home` `End` or `gg` ⇧G | A page, and the first and last photo |
| `Space` in the sidebar | Unfold a folder |

The rest are [every app's](../../docs/app-keys.md). Install it from Launcher › System › Install or with `nightdrive apps install photos`; it opens from the launcher or with `photos open`.

## The library

- The timeline has every photo in `~/Pictures` and its folders, newest first. `Screenshots` and `Wallpapers` are kept off it, as places of their own, and so are the folders you hide.
- A photo's date is the one its camera wrote (EXIF), else the file's.
- JPEG, PNG, HEIC, WebP, AVIF, GIF, TIFF and BMP. Videos aren't shown yet. HEIC from an iPhone needs `libheif-ffmpeg`, from RPM Fusion.
- Folders whose name starts with a dot are left out. A folder linked in from another disk is part of the library.
- The index and the thumbnails are in `~/.cache/nightdrive/photos`, and are made again if you delete them. Your photos are never changed.

## In a terminal

| Command | What it does |
| --- | --- |
| `photos timeline` | Every photo by month (`--month 2026-12` one month, `--counts` only how many) |
| `photos folders` | The folders and how many photos each has |
| `photos folder NAME` | A folder's photos, those in the folders in it too |
| `photos info FILE` | When it was taken, its dimensions, size and camera |
| `photos sync` | Reads what is new and makes the missing thumbnails now, rather than in the background |
| `photos view FILE` | A file any program can show: the photo itself, or a JPEG or PNG copy of a HEIC, WebP, AVIF or TIFF |
| `photos open` | The window (`photos quit` closes it, `photos log` shows what it says) |
| `photos watch` | Stays, and prints a line at each change in the library |

`--json` gives the answer as JSON; `--cached` answers from the index, without looking for new photos first. `PHOTOS_DIR` points the command at another folder.

Hidden folders are a list in `~/.config/nightdrive/settings/photos.json`, by their path in the library: `{"hidden": ["Shots", "Norway/Old"]}`.

Needs: python3-gobject, gdk-pixbuf2, glycin-loaders, libgexiv2

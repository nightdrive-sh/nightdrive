# Photos

Your photos in `~/Pictures`, by the day each was taken. The folders are the real ones on the disk, so Files and every other program see the same library. The window isn't here yet: this is the library under it, which the `photos` command shows in a terminal.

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
| `photos watch` | Stays, and prints a line at each change in the library |

`--json` gives the answer as JSON; `--cached` answers from the index, without looking for new photos first. `PHOTOS_DIR` points the command at another folder.

Hidden folders are a list in `~/.config/nightdrive/settings/photos.json`, by their path in the library: `{"hidden": ["Shots", "Norway/Old"]}`.

Needs: python3-gobject, gdk-pixbuf2, glycin-loaders, libgexiv2

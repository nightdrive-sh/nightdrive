# Maps

A map of the world from [OpenStreetMap](https://www.openstreetmap.org)'s data, drawn in your desk's colours: the ground and roads follow the theme, and it turns light with a key. Search finds addresses and places as you type, and a place's card has what OpenStreetMap knows of it: opening hours, phone, website. It opens where you left it.

Your favourites are in the sidebar and on the map, the same on all your computers with a [Hub](../../docs/hub.md#maps-favourites).

Being built: routes come next.

## Using it

| Keys | |
| --- | --- |
| `/` ⌘F | Search: `↑` `↓` pick, `⏎` goes there; coordinates (`60.17, 24.94`) work too |
| Click, or a right click | What is there |
| `c` | Copy the place's address |
| `w` | Open its website |
| `f` | Save it to Favourites, with a name, an icon and a note of your own; on a saved one, change them (`r` too) |
| `d` | Remove it from Favourites (⌘Z puts it back) |
| `Esc` | Close its card |
| Arrows | Move the map (`j` `k` down and up) |
| `+` `-` | Zoom in, out |
| `0` | Where the map was when it opened; again, back to where you were |
| `t` | Light or dark map |
| Drag, the wheel or two fingers, a pinch, a double click | Move the map; zoom at the pointer |
| `Tab` or `h` | To the sidebar and back: Favourites, and Recents, the last 20 places (`d` takes one out, ⌘Z puts it back) |
| ⌘R | Load the map again |
| `?` | Maps' keys |

- `maps at 60.17,24.94` opens it at a place; a third number is the zoom (2 the world, 14 a town's streets).
- `maps open "Mannerheimintie 10, Helsinki"` opens it at an address or a place, and `geo:` links from other apps open in it.
- `maps search WORDS` lists what it finds, those near where Maps was left first (`--at LAT,LNG` near elsewhere, `--limit N`); `maps here LAT,LNG` tells what is there, and `maps place ID` all of one place. `--json` for scripts.
- **Favourites** are found in the search by their names too. Your [Places](../../docs/reminders.md#places) that have a centre are among them. *Make it a Place* (a right click on a favourite) lets Remind and Schedule use one, and your phone tell when you come and go; a Place is changed in Settings › Network › Places.
- `maps favourites` lists them (`--json` for scripts). Each is a file in `~/.local/share/nightdrive/maps`, readable by you alone.
- **Open now** is told in the place's own time, from its opening hours in OpenStreetMap. Hours it can't be sure of are shown as they are written, and holidays may differ. What is missing or wrong anyone can fix at openstreetmap.org.
- On a first start it opens at your time zone's city. Maps doesn't ask where you are.
- **What it sends:** the part of the map you look at is fetched from [OpenFreeMap](https://openfreemap.org), which so sees your address and what you look at, as any map's server does. It needs no account or key, and no cookies are kept. What you have looked at stays on the disk (at most 256 MB), so it opens at once the next time. What you type in the search, and roughly where you look (to a kilometre), goes to [Photon](https://photon.komoot.io); a place you open or click goes to [Nominatim](https://nominatim.openstreetmap.org). Neither gets anything about you beyond your address on the net. Their answers are kept in `~/.cache/nightdrive/maps`, Recents in `~/.local/state/maps`.

## Installing

Launcher › System › Install › Plugins › Maps. It installs `qt6-qtwebengine` (about 270 MB), which draws the map, and needs Nightdrive's Quickshell 0.3.2-4 or newer (`nightdrive update`).

The map is drawn by [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), which comes with it. Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap on the OpenMapTiles schema, search by Photon and Nominatim.

Needs: qt6-qtwebengine (installed with it), Quickshell 0.3.2-4 or newer
Keys: Hyper O

# Maps

A map of the world from [OpenStreetMap](https://www.openstreetmap.org)'s data, drawn in your desk's colours: the ground and roads follow the theme, and it turns light with a key. Search finds addresses and places as you type, and a place's card has what OpenStreetMap knows of it: opening hours, phone, website. It opens where you left it.

Your favourites are in the sidebar and on the map, the same on all your computers with a [Hub](../../docs/hub.md#maps-favourites).

It finds the way from one place to another by car, by bike or on foot, with its steps.

## Using it

| Keys | |
| --- | --- |
| `/` ⌘F | Search: `↑` `↓` pick, `⏎` goes there; coordinates (`60.17, 24.94`) work too |
| Click, or a right click | What is there |
| `c` | Copy the place's address |
| `w` | Open its website |
| `f` | Save it to Favourites, with a name, an icon and a note of your own; on a saved one, change them (`r` too) |
| `d` | Remove it from Favourites (⌘Z puts it back) |
| `⇧R` | Route here; without a place, one asked for ([Routes](#routes)) |
| `Esc` | Close its card, then the route |
| Arrows | Move the map (`j` `k` down and up) |
| `+` `-` | Zoom in, out |
| `0` | Where the map was when it opened; again, back to where you were |
| `t` | Light or dark map |
| Drag, the wheel or two fingers, a pinch, a double click | Move the map; zoom at the pointer |
| `Tab` or `h` | To the sidebar and back: Favourites, and Recents, the last 20 places (`d` takes one out, ⌘Z puts it back) |
| ⌘R | Load the map again, and a route that failed |
| ⌘, | Settings: how a new route goes, kilometres or miles |
| `?` | Maps' keys |

- `maps at 60.17,24.94` opens it at a place; a third number is the zoom (2 the world, 14 a town's streets).
- `maps open "Mannerheimintie 10, Helsinki"` opens it at an address or a place, and `geo:` links from other apps open in it, unless you chose another app for them (Settings › Apps › Default apps).
- `maps search WORDS` lists what it finds, those near where Maps was left first (`--at LAT,LNG` near elsewhere, `--limit N`); `maps here LAT,LNG` tells what is there, and `maps place ID` all of one place. `--json` for scripts.
- **The Launcher's search** (⌘Space) finds your favourites, and its *Search Maps for it* row looks up what you typed; `Enter` opens a place here, and on that page `Shift+Enter` copies its address. Settings › Launcher › Include places turns them off.
- **Favourites** are found in the search by their names too. Your [Places](../../docs/reminders.md#places) that have a centre are among them. *Make it a Place* (a right click on a favourite) lets Remind and Schedule use one, and your phone tell when you come and go; a Place is changed in Settings › Network › Places.
- `maps favourites` lists them (`--json` for scripts). Each is a file in `~/.local/share/nightdrive/maps`, readable by you alone.
- `maps route FROM TO` tells the way in the terminal ([Routes](#routes)).
- **Open now** is told in the place's own time, from its opening hours in OpenStreetMap. Hours it can't be sure of are shown as they are written, and holidays may differ. What is missing or wrong anyone can fix at openstreetmap.org.
- On a first start it opens at your time zone's city. Maps doesn't ask where you are.
- **What it sends:** the part of the map you look at is fetched from [OpenFreeMap](https://openfreemap.org), which so sees your address and what you look at, as any map's server does. It needs no account or key, and no cookies are kept. What you have looked at stays on the disk (at most 256 MB), so it opens at once the next time. What you type in the search, and roughly where you look (to a kilometre), goes to [Photon](https://photon.komoot.io); a place you open or click goes to [Nominatim](https://nominatim.openstreetmap.org), and a route's two ends to [FOSSGIS's Valhalla](https://routing.openstreetmap.de/about.html). None of them gets anything about you beyond your address on the net. Their answers are kept in `~/.cache/nightdrive/maps`, Recents in `~/.local/state/maps`.

## With Claude

Claude finds places and their opening hours, and the way from one to another ("how long by bike from the station to the stadium?"), and saves a place in Favourites, with Undo.

- Your favourites are kept from it until you turn on Settings › Claude › Access › Maps › Your favourites.
- Where your Places are (home, work) it never gets, not by a route to one or a favourite saved at one either.

## Routes

*Route here* on a place's card (`⇧R`), or the route button in the search. The end that is missing is asked for: search it, click it on the map, or pick a favourite in the sidebar. The way is then on the map and its steps in the sidebar, where a click on one shows its place. Other ways there, when there are any, are grey: click one, or its row.

| Keys | |
| --- | --- |
| `m` | By car, by bike, on foot. A new route goes as the last one, or as chosen in Settings |
| `b` | The way back |
| `1`–`3` | The ways, the best first |
| `j` `k` in the sidebar | On through the ways and the steps |
| `Esc` | Close the route |

- `maps route FROM TO [--mode car|bike|foot]` tells the way and its steps, by car unless Settings says otherwise; each end is coordinates, a favourite's name, or an address or a place. `--json` for scripts.
- Times know nothing of the traffic, and there is no guidance as you go.
- **No public transport yet.**
- The server is a free public one, for fair use: about 1500 km at most by car and 100 km on foot, as the crow flies.

## Installing

Launcher › System › Install › Plugins › Maps. It installs `qt6-qtwebengine` (about 270 MB), which draws the map, and needs Nightdrive's Quickshell 0.3.2-4 or newer (`nightdrive update`).

The map is drawn by [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), which comes with it. Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap on the OpenMapTiles schema, search by Photon and Nominatim, routes by [Valhalla](https://github.com/valhalla/valhalla) on FOSSGIS's server. A road that is wrong anyone can [fix](https://www.openstreetmap.org/fixthemap).

Needs: qt6-qtwebengine (installed with it), Quickshell 0.3.2-4 or newer
Keys: Hyper O

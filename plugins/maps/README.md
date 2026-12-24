# Maps

A map of the world from [OpenStreetMap](https://www.openstreetmap.org)'s data, drawn in your desk's colours: the ground and roads follow the theme, and it turns light with a key. It opens where you left it.

Being built: the search, favourites and routes come next, and their places in the sidebar are empty until then.

## Using it

| Keys | |
| --- | --- |
| Arrows | Move the map (`j` `k` down and up) |
| `+` `-` | Zoom in, out |
| `0` | Where the map was when it opened; again, back to where you were |
| `t` | Light or dark map |
| Drag, the wheel or two fingers, a pinch, a double click | Move the map; zoom at the pointer |
| `Tab` or `h` | To the sidebar and back |
| ⌘R | Load the map again |
| `?` | Maps' keys |

- `maps at 60.17,24.94` opens it at a place; a third number is the zoom (2 the world, 14 a town's streets).
- On a first start it opens at your time zone's city. Maps doesn't ask where you are.
- **What it sends:** the part of the map you look at is fetched from [OpenFreeMap](https://openfreemap.org), which so sees your address and what you look at, as any map's server does. It needs no account or key, and no cookies are kept. What you have looked at stays on the disk (at most 256 MB), so it opens at once the next time.

## Installing

Launcher › System › Install › Plugins › Maps. It installs `qt6-qtwebengine` (about 270 MB), which draws the map, and needs Nightdrive's Quickshell 0.3.2-4 or newer (`nightdrive update`).

The map is drawn by [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), which comes with it. Map data © OpenStreetMap contributors (ODbL), tiles by OpenFreeMap on the OpenMapTiles schema.

Needs: qt6-qtwebengine (installed with it), Quickshell 0.3.2-4 or newer
Keys: Hyper O

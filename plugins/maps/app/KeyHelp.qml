import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. shell.qml's AppKeys does what they say
QtObject {
    readonly property var groups: [
        { title: "Map", keys: [
            ["← → ↑ ↓", "Move the map (j k: down, up)"],
            ["+  −", "Zoom in, out"],
            ["click", "What is there; a right click too"],
            ["0", "Where the map was when it opened, and back"],
            ["⇧L", "Where this computer is; Esc takes it off the map"],
            ["t", "Light or dark map"],
            ["e", "Charging points on or off (Finland); a route's in place of its steps"],
            ["⇧P  ⇧C", "Their least power, their plug"],
            ["drag", "Move the map; the wheel, two fingers or a pinch zoom"],
            ["double click", "Zoom in there"],
            Shared.line("reload", "Load the map again, and a route that failed")] },
        { title: "Search and the place found", keys: [
            Shared.line("search", "Search (↑ ↓ pick, ⏎ goes there)"),
            Shared.line("copy", "Copy the place's address"),
            ["w", "Open its website"],
            ["⇧R", "Route here; without a place, one asked for"],
            ["f", "Save it to Favourites; a saved one's name, icon and note"],
            Shared.line("close", "Close its card")] },
        { title: "Route", keys: [
            ["⇧H", "Route home, from the open place or one you pick"],
            ["m", "By car, by bike, on foot"],
            ["b", "The way back"],
            Shared.line("views", "Its ways, the best first, and its steps"),
            Shared.like("move", "↑ ↓  j k", "In the sidebar: its ways and steps, each on the map"),
            Shared.line("close", "Close the route")] },
        { title: "Favourites and Recents, in the sidebar", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.like("back", "h", "From the map to the sidebar (↑ ↓ j k pick)"),
            Shared.line("open", "Back to the map"),
            Shared.line("ends", "Its first, last row"),
            Shared.line("rename", "Edit a favourite's name, icon and note, or your home or work address"),
            Shared.line("delete", "Remove it from Favourites or Recents, or remove your home or work address"),
            Shared.line("undo", "Put it back"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("settings"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

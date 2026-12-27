import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. shell.qml's AppKeys does what they say
QtObject {
    readonly property var groups: [
        { title: "Map", keys: [
            ["← → ↑ ↓", "Move the map (j k: down, up)"],
            ["+  −", "Zoom in, out"],
            ["click", "Show what's there"],
            ["right click", "Menu of a favourite, Home or Work (in the sidebar too)"],
            ["0", "Back to the starting view"],
            ["⇧L", "My location (Esc hides it)"],
            ["t", "Light or dark map"],
            ["e", "Show or hide charging points, or on an electric car's route those along it"],
            ["⇧T", "Show or hide accidents and road works"],
            ["⇧P  ⇧C", "Change minimum power, plug type"],
            ["drag", "Move the map; scroll or pinch to zoom"],
            ["double click", "Zoom in"],
            Shared.line("reload", "Reload the map")] },
        { title: "Search and places", keys: [
            Shared.line("search", "Search, or pick a kind of service (↑ ↓ to choose, ⏎ to open)"),
            Shared.line("goto", "Go to a favourite, a recent place or a kind of service: a few letters, ⏎"),
            Shared.line("copy", "Copy the address"),
            ["w", "Open the website"],
            ["a", "Search this area again for the same services"],
            ["⇧O", "Only services open now"],
            ["⇧R", "Directions to this place, or choose one"],
            ["f", "Save to Favourites, or edit a favourite; with a route open, save the route"],
            Shared.line("close", "Close the card, then end the search for services")] },
        { title: "Route", keys: [
            ["⇧H", "Directions home, from the open place or one you choose"],
            ["m", "Switch between Car, Bike and Walk"],
            ["b", "Reverse the route"],
            ["⇧S", "Show or hide the steps (e: all the chargers on the way)"],
            ["<  >", "Less, more charge at the start (with your electric car in Settings)"],
            ["⇧N", "Add all the charging stops proposed (when the car's charge isn't enough)"],
            ["⇧X", "Change the open charging stop to another charger (n accepts it, d removes one on the route)"],
            ["⇧E  ⇧F  ⇧K", "Suggest a stop on the way: charging, food, a cafe"],
            [",  .", "Look earlier, later on the route than the stop suggested"],
            ["⇧W", "Winter's extra consumption on or off"],
            Shared.line("new", "New route; with one open, add a stop: the open place, or one you choose"),
            ["⌥↑  ⌥↓", "Move a stop, the start or the destination up, down (or drag it)"],
            Shared.like("delete", "d", "Remove a stop (in the sidebar)"),
            Shared.line("views", "Alternative routes (with stops, once Other ways is open)"),
            Shared.like("move", "↑ ↓  j k", "Previous, next row (in the sidebar; ⏎ picks the route or opens the row)"),
            Shared.line("close", "Close the route")] },
        { title: "Sidebar", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.like("back", "h", "Go to the sidebar (↑ ↓ or j k to move)"),
            Shared.line("open", "Back to the map; on a saved route, open it; on More…, show the rest; on a route's stop, choose another"),
            ["⌥↑  ⌥↓", "Move a favourite up, down (or drag it)"],
            Shared.line("ends", "First, last row"),
            Shared.line("rename", "Edit a favourite, a saved route's name, or your home or work address"),
            Shared.line("delete", "Remove a favourite, a saved route, a recent place, or your home or work address"),
            Shared.line("undo", "Undo"),
            Shared.line("panes", "Switch between the map and the sidebar"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("settings"),
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

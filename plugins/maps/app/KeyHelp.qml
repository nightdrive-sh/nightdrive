import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. shell.qml's AppKeys does what they say
QtObject {
    readonly property var groups: [
        { title: "Map", keys: [
            ["← → ↑ ↓", "Move the map (j k: down, up)"],
            ["+  −", "Zoom in, out"],
            ["0", "Where the map was when it opened, and back"],
            ["t", "Light or dark map"],
            ["drag", "Move the map; the wheel, two fingers or a pinch zoom"],
            ["double click", "Zoom in there"],
            Shared.line("reload", "Load the map again")] },
        { title: "Sidebar", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.like("back", "h", "From the map to the sidebar (↑ ↓ j k pick)"),
            Shared.line("open", "Back to the map"),
            Shared.line("ends", "Its first, last row"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

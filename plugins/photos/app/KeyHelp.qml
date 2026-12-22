import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?): PhotoKeys does what they say, with the shared ones from the kit's AppKeys
QtObject {
    readonly property var groups: [
        { title: "Photos", keys: [
            ["← →  h l", "The photo before, after"],
            Shared.line("move", "The row above, below"),
            Shared.line("ends"),
            ["PgUp  PgDn", "A page up, down"],
            Shared.like("open", "o  ⏎", "Open"),
            ["Space", "Open, and close"],
            ["⌘+ ⌘−  + −", "Larger, smaller"],
            ["i", "Open with its info"]] },
        { title: "A photo open", keys: [
            ["← →  h l", "The photo before, after"],
            ["z", "Pixel for pixel, or whole"],
            ["⌘+ ⌘−  + −", "Zoom in, out"],
            ["⌘0", "The whole photo"],
            ["i", "Its info"],
            Shared.line("close", "Back to the photos (or ⏎, Space)")] },
        { title: "The sidebar", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("panes"),
            ["Space", "In the sidebar: unfold a folder with folders in it"],
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

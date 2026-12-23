import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. AppKeys does what they say
QtObject {
    readonly property var groups: [
        { title: "Settings", keys: [
            Shared.line("move"),
            Shared.line("ends"),
            Shared.line("open", "Turn it on or off, or open its choices"),
            ["←  →", "A slider down, up (⏎ mutes)"],
            Shared.line("search", "Search every setting (Esc: back to the page)")] },
        { title: "Top bar’s items, Background", keys: [
            ["⌥↑  ⌥↓", "Move the item"],
            ["h j k l", "Among the pictures (⏎ uses one)"],
            Shared.line("delete", "Move a picture of yours to the trash"),
            Shared.line("close", "Back to the page")] },
        { title: "Pages", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("back", "To the sidebar (j k pick; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] },
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

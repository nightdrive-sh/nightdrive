import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (?), the shared ones in the app's own words. AppKeys does what they say
QtObject {
    // Of the page, or of the view in its place (ViewPane.qml), whose keys are its own
    function of(view) { return ({ displays: displays, access: access }[view] || page).concat(common) }
    readonly property var displays: [
        { title: "Arrange displays", keys: [
            ["Tab  ⇧Tab", "Pick the next or the previous screen"],
            Shared.like("move", "← → ↑ ↓", "Move the picked screen that way"),
            ["m", "Make it the main display: workspaces 1–9"],
            ["a", "Put a virtual screen away, or bring it back"],
            Shared.like("move", "j  k", "Among its resolutions, scales and refresh rates (⏎ uses one)"),
            ["{Drag}", "Move a screen: it lands beside the nearest one"],
            ["{Drag to Away}", "Put a virtual screen out of the pointer's reach"],
            Shared.like(["close", "back"], "Esc  h", "Back to the page")] },
        { title: "Pages", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("sidebar")] }
    ]
    readonly property var access: [
        { title: "Access", keys: [
            Shared.line("move", "Move between the areas"),
            Shared.line("ends"),
            ["← →  h l", "Read, Modify, Delete, the area's details"],
            Shared.like("open", "o  ⏎  Space", "Choose (or the details, on More ›)"),
            ["1  2  3", "Allow, Ask, No"],
            ["i", "The area's details"],
            Shared.line("close", "Back to the page")] },
        { title: "An area's details", keys: [
            Shared.like("move", "↑ ↓  j k  Space", "Pick one of its choices, turn it on or off"),
            Shared.like(["open", "close", "back"], "⏎  Esc  h  ←", "Back to the areas")] },
        { title: "Level", keys: [
            ["⌘1  ⌘2  ⌘3", "Strict, Normal, Open"]] },
        { title: "Pages", keys: [
            Shared.line("stepView"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] }
    ]
    readonly property var page: [
        { title: "Settings", keys: [
            Shared.line("move"),
            Shared.line("ends"),
            Shared.line("open", "Turn it on or off, open its choices, or write it"),
            Shared.line("copy", "Copy an address (⏎ too)"),
            ["←  →", "A slider down, up (⏎ mutes)"],
            Shared.line("delete", "Remove the row, where it has a bin, or a picture of yours (asks first)"),
            Shared.line("search", "Search every setting, or the apps on a page of them (Esc: back to the page)")] },
        { title: "Top bar’s items, microphones, Background", keys: [
            ["⌥↑  ⌥↓", "Move it up, down"],
            ["← → ↑ ↓  h j k l", "Among the pictures (⏎ uses one; ← h from the first column: back to the page)"],
            Shared.line("close", "Back to the page")] },
        { title: "Pages", keys: [
            Shared.line("views"),
            Shared.line("stepView"),
            Shared.line("back", "To the sidebar (j k pick; l ⏎ → back)"),
            Shared.line("panes", "To the sidebar, and back"),
            Shared.line("sidebar")] }
    ]
    readonly property var common: [
        { title: "Window", keys: [
            Shared.line("help"),
            Shared.line("quit")] }
    ]
}

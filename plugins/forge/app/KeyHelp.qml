import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). WindowKeys.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Library", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.like("open", "l  →  o  ⏎", "Open: its material, copies and time"),
            ["p", "Print again, with the same settings"],
            Shared.line("select", "Mark, and on to the next; on the way; all (Ctrl-click one, ⇧-click a span, Esc lets go)"),
            ["p", "With several marked: print them together, on one plate"],
            Shared.line("new", "Add a model (or drop it on the window)"),
            Shared.line("rename"),
            Shared.line("delete", "To the trash (the marked ones)"),
            Shared.line("undo", "Undo a rename or the trash"),
            Shared.line("search", "Search your prints"),
            Shared.line("back", "To the sidebar")] },
        { title: "A print's page", keys: [
            ["⏎", "Print (asks first about the bed and the filament)"],
            Shared.line("move", "Material"),
            ["+  −", "Copies"],
            ["m", "Another model of a zip"],
            ["0", "Look at the whole bed again"],
            Shared.like(["back", "close"], "h  ←  Esc", "Back to the library")] },
        { title: "Before it prints", keys: [
            Shared.like("open", "⏎", "The bed is empty, the filament is right: print"),
            ["f", "Print with another filament"],
            Shared.line("close", "Not now")] },
        { title: "While it prints", keys: [
            ["Space", "Pause, or go on"],
            ["⇧S", "Stop it for good (asks first)"],
            Shared.line("back", "To the sidebar")] },
        { title: "Window", keys: [
            Shared.line("views", "Library, Printing"),
            ["⌘B", "Show or hide the sidebar"],
            ["⌘,", "Settings: the printer and the library's folder"],
            Shared.line("help"),
            Shared.line("quit", "Quit (a print goes on)")] }
    ]
}

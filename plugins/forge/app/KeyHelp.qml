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
            ["t", "The templates: a name tag, a box, a hook …, made from a few fields"],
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
            ["e", "Change the text or sizes of one made from a template"],
            ["0", "Look at the whole bed again"],
            ["f", "The model alone, full screen"],
            Shared.like(["back", "close"], "h  ←  Esc", "Back to the library")] },
        { title: "Templates", keys: [
            Shared.line("new", "Design your own with Claude"),
            Shared.line("rename", "Rename one of yours"),
            Shared.line("delete", "One of yours to the trash"),
            Shared.line("undo")] },
        { title: "A template's page", keys: [
            Shared.line("claude", "To Claude, who changes it; in its field, hide it"),
            ["e  ↓", "Settings: its sizes and text, over the model"],
            ["Tab", "In Settings: the next field"],
            ["↑ ↓", "In a number: a step up or down"],
            ["⏎", "Print it, or save its fields when it is in the library already"],
            ["⌘⏎", "Only to the library"],
            ["f", "The model alone, full screen"],
            Shared.line("close", "Close Settings; on the page, back")] },
        { title: "The model full screen", keys: [
            ["w  a  s  d", "Fly: forward, left, back, right, while held (⇧ faster)"],
            ["q  e", "Down, up"],
            ["←  →  ↑  ↓", "Turn it, while held (or drag)"],
            ["0", "Look at all of it again (or double-click)"],
            Shared.like("close", "Esc  f", "Back to the page as it was")] },
        { title: "Before it prints", keys: [
            Shared.like("open", "⏎", "The bed is empty, the filament is right: print"),
            ["f", "Print with another filament"],
            ["t", "Choose when it is ready: it starts by itself in time"],
            ["n", "Print now, when it offers to start later"],
            Shared.line("close", "Not now")] },
        { title: "While a print waits for its time", keys: [
            ["⇧S", "Cancel it"]] },
        { title: "While it prints", keys: [
            ["Space", "Pause, or go on"],
            ["⇧S", "Stop it for good (asks first)"],
            Shared.line("back", "To the sidebar")] },
        { title: "Window", keys: [
            Shared.line("views", "Library, Templates, Printing"),
            ["⌘B", "Show or hide the sidebar"],
            ["⌘,", "Settings: the printer, the library's folder and the quiet hours"],
            Shared.line("help"),
            Shared.line("quit", "Quit (a print goes on)")] }
    ]
}

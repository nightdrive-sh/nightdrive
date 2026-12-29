import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml). WindowKeys.qml does what they say: change a key
// there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "Library", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.like("open", "l  →  o  ⏎", "Open: its material, copies and time; a group, its parts"),
            ["p", "Print again, with the same settings"],
            Shared.line("select", "Mark, and on to the next; on the way; all (Ctrl-click one, ⇧-click a span, Esc lets go)"),
            ["p", "With several marked: print them together, on one plate"],
            Shared.line("new", "Add a model (or drop it on the window)"),
            ["t", "The templates: a name tag, a box, a hook …, made from a few fields"],
            Shared.line("rename", "Rename, a group too"),
            Shared.line("delete", "To the trash (the marked ones)"),
            Shared.like(["cut", "paste"], "x  v  ⌘X  ⌘V", "Cut the marked ones or the picked one; v in a group's list moves them in, in the library out"),
            Shared.like("copy", "c  ⌘C", "Nothing: a print isn't copied, + − on its page prints copies"),
            ["⌘G", "Group… the marked ones, or the picked one: a name for them, their shared beginning offered"],
            ["⌘⇧G", "Ungroup a group's row; on prints in a group, take them out"],
            ["Menu  ⇧F10", "Group…, Move to group, Ungroup (or a right click; drag a print onto a group)"],
            Shared.line("undo", "Undo a rename, a group or the trash"),
            Shared.line("search", "Search your prints"),
            Shared.line("claude", "Claude about the picked one, or the marked ones together; again, hide it"),
            Shared.like("back", "h  ←", "Out of a group's list; else to the sidebar"),
            Shared.line("close", "Out of a group's list, or the search")] },
        { title: "A print's page", keys: [
            ["⏎", "Print (asks first about the bed and the filament)"],
            Shared.line("move", "Material"),
            ["+  −", "Copies"],
            ["m", "Another model of a zip"],
            ["⇧M", "The material's values for every print: temperatures, fan, flow …"],
            ["Menu  ⇧F10", "The material's menu: Duplicate, Rename, Delete, Reset to default (or right-click it)"],
            ["e", "Change the text or sizes of one made from a template"],
            ["0", "Look at the whole bed again"],
            ["f", "The model alone, full screen"],
            ["H", "Its prints in History, once it was printed"],
            Shared.line("claude", "Claude about it: does it fit, will it hold, which way up"),
            Shared.like(["back", "close"], "h  ←  Esc", "Back to the library")] },
        { title: "History", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.like("open", "l  →  o  ⏎", "The model's page (not of a deleted one)"),
            ["p", "Print it again, with the model's settings now"],
            ["Space", "Its picture big (or click it): ← → the others, Esc closes"],
            Shared.like(["back", "close"], "h  ←  Esc", "Every print, when only a model's show; then to the sidebar")] },
        { title: "Claude beside the models", keys: [
            ["⇧Tab", "From the field to the card of what it proposes; ⏎ takes it to the page"],
            ["⌘O", "Files to talk over before they are added (or drop them on it)"],
            Shared.line("claude", "Hide it")] },
        { title: "Templates", keys: [
            Shared.line("new", "Design your own with Claude"),
            Shared.line("rename", "Rename one of yours"),
            Shared.line("delete", "One of yours to the trash"),
            Shared.line("undo")] },
        { title: "A template's page", keys: [
            Shared.line("claude", "To Claude, who changes it; again, hide it"),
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
            ["w", "Claude watches it through the camera, and pauses it if it fails"],
            ["n", "Print now, when it offers to start later"],
            Shared.line("close", "Not now")] },
        { title: "While a print waits for its time", keys: [
            ["⇧S", "Cancel it"]] },
        { title: "While it prints", keys: [
            ["Space", "Pause, or go on"],
            ["⇧S", "Stop it for good (asks first)"],
            ["w", "Claude watches it, or stops watching"],
            Shared.like("back", "h  ←", "Out of a group's list; else to the sidebar"),
            Shared.line("close", "Out of a group's list, or the search")] },
        { title: "Window", keys: [
            Shared.line("views", "Library, Templates, History, Printing"),
            Shared.line("stepView", "The one before, after, from anywhere"),
            Shared.line("panes", "Between the sidebar and the page"),
            Shared.line("sidebar", "Show or hide the sidebar"),
            Shared.line("settings", "Settings: the printer, the prints' folder, the quiet hours and Claude's watch"),
            Shared.line("help"),
            Shared.line("quit", "Quit (a print goes on)")] }
    ]
}

import QtQuick
import "kit/SharedKeys.js" as Shared

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml), in the groups it shows them in. shell.qml and
// SnapshotList.qml do what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "VMs", keys: [
            Shared.line("move", "Move"),
            Shared.line("ends"),
            Shared.line("views", "The VM by its place in the sidebar"),
            Shared.like("open", "→  l", "To its snapshots (narrow window: its page)"),
            Shared.line("stepView", "The VM before, after, from its snapshots too"),
            Shared.line("new", "New machine"),
            Shared.line("settings", "Settings: memory, CPUs, disk, ISO, ssh user"),
            Shared.line("rename", "Rename the VM, while it is stopped"),
            Shared.like("delete", "d  ⌘⌫", "Delete the VM, while it is stopped (in the snapshots: the snapshot)"),
            Shared.line("sidebar", "Show or hide the VMs"),
            Shared.like(["close", "back"], "Esc  ←  h", "Narrow window: the VMs")] },
        { title: "Power", keys: [
            ["s", "Start, or shut down"],
            ["⇧S", "Force off: pull the plug"],
            Shared.like("open", "⏎  o", "Bring its display forward, or hide it while it shows"),
            ["Space", "Pause, or resume"],
            Shared.like("paste", "p", "Send the clipboard: paste it there with its own keys"),
            ["⇧P", "Type the clipboard into it as keys, by its keyboard layout (again: stop)"]] },
        { title: "Snapshots", keys: [
            ["t", "Take one, while it is stopped"],
            Shared.line("panes", "To the list, and back"),
            Shared.like(["move", "ends"], "j k  gg ⇧G  Home End", "Move, first, last"),
            Shared.like(["back", "close"], "h  ←  Esc", "Back to the VMs"),
            ["⏎", "Restore, while it is stopped"],
            Shared.line("rename"),
            Shared.like("copy", "c", "Duplicate, while it is stopped"),
            Shared.line("delete", "Delete, while it is stopped")] },
        Shared.group("Window", ["help", "quit"])
    ]
}

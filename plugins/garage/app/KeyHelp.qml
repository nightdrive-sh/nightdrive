import QtQuick

// The window's keys for its key sheet (? and Ctrl+?, kit/KeySheet.qml), in the groups it shows them in. shell.qml and
// SnapshotList.qml do what they say: change a key there, and its line here.
QtObject {
    readonly property var groups: [
        { title: "VMs", keys: [
            ["↑ ↓  j k", "Move"],
            ["gg  ⇧G  Home End", "First, last"],
            ["1–9", "The VM by its place in the sidebar"],
            ["→  l", "To its snapshots (narrow window: its page)"],
            ["n  ⌘N", "New machine"],
            ["⌘,", "Settings: memory, CPUs, disk, ISO, ssh user"],
            ["r  F2", "Rename the VM, while it is stopped"],
            ["d  ⌘⌫", "Delete the VM, while it is stopped (in the snapshots: the snapshot)"],
            ["⌘B", "Show or hide the VMs"],
            ["Esc  ←  h", "Narrow window: the VMs"]] },
        { title: "Power", keys: [
            ["s", "Start, or shut down"],
            ["⇧S", "Force off: pull the plug"],
            ["⏎  o", "Bring its display forward, or hide it while it shows"],
            ["Space", "Pause, or resume"],
            ["p", "Send the clipboard: paste it there with its own keys"],
            ["⇧P", "Type the clipboard into it, as on a US keyboard"]] },
        { title: "Snapshots", keys: [
            ["t", "Take one, while it is stopped"],
            ["Tab", "To the list, and back"],
            ["j k  gg ⇧G  Home End", "Move, first, last"],
            ["h  ←  Esc", "Back to the VMs"],
            ["⏎", "Restore, while it is stopped"],
            ["r  F2", "Rename"],
            ["c", "Duplicate, while it is stopped"],
            ["d  Del  ⌘⌫", "Delete, while it is stopped"]] },
        { title: "Window", keys: [
            ["?", "These keys"],
            ["⌘Q", "Quit"]] }
    ]
}

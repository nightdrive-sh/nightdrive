import QtQuick
import Quickshell

// The windows of their own that nothing shows before they are asked for, each over its own IPC target. shell.qml makes them
// after the bar's first frame (#6051), not when first asked for: their targets have to be there for the one who asks.
Scope {
    // Claude's card over the launcher and the bar's menus, which step aside for it: not one shown in its conversation
    readonly property bool claudeAsks: confirm.open && !confirm.inlined

    ClaudeConfirm { id: confirm }   // first: a tool of Claude's may be waiting to ask

    PowerDialog {}

    Picker {}

    CodeDialog {}

    AirPodsSettings {}

    ThemeEditor {}

    SharePicker {}

    ClaudeWrite {}

    // The installed plugins' windows of their own (their <Name>Dialog.qml, TopBar.plugin.dialogs: Tasks' New task),
    // each opened over its own IPC target. A LazyLoader, as a plain Loader takes only Items and these are windows
    Instantiator {
        model: TopBar.plugin.dialogs
        delegate: LazyLoader { active: true; source: "file://" + modelData }
    }
}

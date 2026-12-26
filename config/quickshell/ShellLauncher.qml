import QtQuick
import Quickshell

// The launcher with what closes it and what it closes. shell.qml makes it right after the bar's first frame (#6051): it is
// the shell's biggest part (every level's file), and made before the bar it held that back by a third.
// `shell` is shell.qml's root, null for the moment between this being made and given it.
Scope {
    id: root
    property var shell: null
    readonly property bool open: launcher.open
    function close() { launcher.open = false }

    Launcher {
        id: launcher
        // a password prompt or Claude's card goes over it
        stepAside: !!root.shell && root.shell.covered
        extSource: root.shell && root.shell.localLauncher ? "local/LauncherExtension.qml" : ""
        onOpenMenu: name => root.shell.openMenuFromLauncher(name)
    }
    // An open bar menu (the core's or a plugin's) and Ask Claude's toast close when the launcher opens: their keyboard
    // focus would otherwise keep the keys from the launcher. A Connections: an
    // onOpenChanged on the Launcher instance above didn't run (Launcher has its own).
    Connections {
        target: launcher
        function onOpenChanged() { if (launcher.open) { root.screenName = root.shell.focusedScreen().name; root.shell.launcherOpened() } }
    }
    // A click on another screen closes the launcher too. It has no screen of its own: Hyprland puts it on the focused one.
    property string screenName: ""
    OutsideClick {
        active: launcher.visible
        exceptScreen: root.screenName
        onClicked: launcher.open = false
    }
}

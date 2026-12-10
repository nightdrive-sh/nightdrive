import QtQuick
import qs
import qs.kit as Kit

// Ferry's menu, under the header: why the other devices can't reach this computer, if they can't (from
// `ferry list --json`: on, tailscale, serving). It stays through a drop: hiding it would move the drop area under
// the cursor. The apps' kit's note in the warning colour, as the apps show such a line (#4978). Not selectable: its
// TextEdit would take the focus on a click, and the menu's arrows and Enter would stop working until it reopened.
Kit.AppNote {
    required property var menu
    readonly property var st: menu.st
    c: look
    tone: Theme.warning
    closable: false
    text: !st ? ""
        : !st.on ? "Ferry's server isn't running. Turn it on: Settings › Apps › Nightdrive apps › Ferry."
        : !st.tailscale ? "Tailscale is off: your other devices can't reach this computer."
        : !st.serving ? "Not on the tailnet yet. Run once: sudo tailscale set --operator=$USER, then: ferry enable"
        : ""
    Kit.AppLook { id: look }
}

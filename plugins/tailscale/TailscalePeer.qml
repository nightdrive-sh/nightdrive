import QtQuick
import qs

// One machine in Tailscale's menu: a click opens ssh to it (sshAllowed and an online computer), else copies its IP; the
// copy button at the right edge always copies. An offline one `nightdrive wake` has learned has a Wake button too.
Item {
    id: peer
    required property var menu          // TailscaleMenu: ssh(), copy(), sshable(), copied
    required property var modelData     // { host, dns, ip, online, os, owner }
    property bool sshAllowed: true      // another user's machine copies on a click: ssh there isn't ours to offer
    readonly property bool canSsh: sshAllowed && menu.sshable(modelData)
    readonly property bool copied: menu.copied === modelData.ip
    // Its name in `nightdrive wake`, "" when it can't be woken from here (another user's isn't ours to wake either)
    readonly property string wakeName: {
        const m = sshAllowed && !modelData.online ? WakeMachines.find(modelData.host, modelData.dns) : null
        return m ? m.name : ""
    }
    readonly property bool waking: wakeName !== "" && WakeMachines.isWaking(wakeName)

    height: row.height

    // Dimmed when offline; Wake is beside it, not in it, so it keeps its full colour
    MenuRow {
        id: row
        width: parent.width
        icon: /mac|ios/i.test(peer.modelData.os) ? "laptop" : /android/i.test(peer.modelData.os) ? "smartphone" : "server"
        label: peer.modelData.host
        // Beside Wake only the check tells of a copy: the shorter "copied" would give a long name more room and move Wake
        // under the pointer, where a double click on the IP would press it
        detail: peer.copied && peer.wakeName === "" ? "copied" : peer.modelData.ip
        reserve: peer.wakeName !== "" ? wake.width : 0
        opacity: peer.modelData.online ? 1 : 0.5
        // The copy icon takes the check's place at the right edge, so the IP stays beside it; smaller than a row's icon
        checkIcon: peer.copied ? "check" : "copy"
        checkIconSize: 13
        onClicked: peer.canSsh ? peer.menu.ssh(peer.modelData.host) : peer.menu.copy(peer.modelData.ip)

        // The copy button over the icon: its own faint background under the mouse, above the row's own MouseArea (z),
        // so a click there copies instead of opening ssh
        Rectangle {
            z: -1   // under the icon, over the row's background
            anchors { right: parent.right; rightMargin: row.pad - 6; verticalCenter: parent.verticalCenter }
            width: 25; height: 24; radius: 5
            color: copyArea.containsMouse && !MenuPointer.pointerAway ? Theme.sel : "transparent"
        }
        MouseArea {
            id: copyArea
            z: 1
            anchors { right: parent.right; rightMargin: row.pad - 6; verticalCenter: parent.verticalCenter }
            width: 25; height: 24
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: peer.menu.copy(peer.modelData.ip)
        }
    }

    // Wake: a small round-ended button, as Reminders' Done and Later, beside the name: the IP and its copy button stay
    // together at the right edge. The arrows (⌘⇧Space) come to it after its row
    Rectangle {
        id: wake
        property bool navSelected: false
        readonly property bool navEnabled: visible
        function navActivate() { WakeMachines.wake(peer.wakeName) }
        readonly property bool lit: navSelected || wakeArea.containsMouse && !MenuPointer.pointerAway

        visible: peer.wakeName !== "" && !peer.waking
        x: row.labelEnd + 8
        anchors.verticalCenter: parent.verticalCenter
        width: wakeText.implicitWidth + 18; height: 22; radius: 11
        color: lit ? Theme.sel : "transparent"
        border { width: 1; color: lit ? Theme.primary : Theme.border }
        Text {
            id: wakeText
            anchors.centerIn: parent
            text: "Wake"
            color: Theme.accent
            font { family: Theme.font; pixelSize: Theme.px(9); letterSpacing: 0.8 }
        }
    }
    BusyDots {   // in the button's place, so nothing else on the row moves
        visible: peer.waking
        anchors.centerIn: wake
    }
    // Beside the button, not in it: it stays while the button is away, so a double click's second press isn't the row's,
    // which would copy the IP over the clipboard
    MouseArea {
        id: wakeArea
        visible: peer.wakeName !== ""
        anchors.fill: wake
        hoverEnabled: true
        cursorShape: peer.waking ? Qt.ArrowCursor : Qt.PointingHandCursor
        onClicked: WakeMachines.wake(peer.wakeName)   // does nothing while it is being woken
    }
}

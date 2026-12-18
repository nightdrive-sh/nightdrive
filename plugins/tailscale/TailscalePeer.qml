import QtQuick
import qs

// One machine in Tailscale's menu (#5056). A click on its row opens it: the row gets the open background and its buttons
// come under it (Terminal, Screen, Wake); a second click closes it, and opening another closes this one (menu.openPeer). The copy
// button at the row's right edge copies the IP without opening anything. A row with nothing to do (a phone, another
// user's machine, an offline one that can't be woken from here) doesn't open: it isn't clickable, only its copy button is.
Rectangle {
    id: peer
    required property var menu          // TailscaleMenu: ssh(), close(), copy(), sshable(), copied, openPeer, toggleRow(), mouseOk()
    required property var modelData     // { host, dns, ip, online, os }
    property bool sshAllowed: true      // another user's machine: ssh and Wake there aren't ours to offer
    readonly property bool canSsh: sshAllowed && menu.sshable(modelData)
    readonly property bool copied: menu.copied === modelData.ip
    // Its name in `nightdrive wake`, "" when it can't be woken from here
    readonly property string wakeName: {
        const m = sshAllowed && !modelData.online ? WakeMachines.find(modelData.host, modelData.dns) : null
        return m ? m.name : ""
    }
    readonly property bool waking: wakeName !== "" && WakeMachines.isWaking(wakeName)
    // Its name in `nightdrive connect` when its screen can be shown here (#5058): on, and known to run Nightdrive's
    // desktop (ConnectScreens), "" else: a server, a Mac
    readonly property string screenName: {
        const m = canSsh ? ConnectScreens.find(modelData.host, modelData.dns) : null
        return m ? m.name : ""
    }
    readonly property bool connecting: screenName !== "" && ConnectScreens.isConnecting(screenName)
    readonly property string key: modelData.dns || modelData.host + " " + modelData.ip

    // What can be done with it, in the buttons' order. Another is one more entry here and its case in act()
    readonly property var actions: {
        const a = []
        if (canSsh) a.push({ id: "ssh", icon: "terminal", label: "Terminal" })
        // Its window open here (#5059): "Screen ✕", the name bringing it forward and ✕ ending it, as ⌘W over it goes to
        // that computer. One pill, so the buttons stay on one line (a Close of its own took a second, #5402)
        if (screenName !== "") a.push({ id: "screen", icon: "monitor", label: "Screen", trail: ConnectScreens.isOpen(screenName) })
        if (wakeName !== "") a.push({ id: "wake", icon: "power", label: "Wake" })
        return a
    }
    function act(id) {
        if (id === "ssh") menu.ssh(modelData.host)
        else if (id === "screen") ConnectScreens.open(screenName)   // its window closes the menu (TailscaleMenu)
        else if (id === "close") { ConnectScreens.close(screenName); menu.close() }
        else if (id === "wake") WakeMachines.wake(wakeName)   // does nothing while it is being woken
    }
    readonly property alias mainRow: row   // for the menu and its test
    readonly property alias copyButton: copy
    readonly property bool open: actions.length > 0 && menu.openPeer === key
    onOpenChanged: menu.openRow = open ? row : menu.openRow === row ? null : menu.openRow
    Component.onDestruction: if (menu.openRow === row) menu.openRow = null   // its section closed, or it left the list
    Component.onCompleted: if (open) menu.openRow = row   // a refresh that changed the list makes the rows anew
    width: parent ? parent.width : 300
    height: top.height + (open ? buttons.height + 8 : 0)
    color: "transparent"
    // A faint wash of the theme colour, as a tinted row's, so the buttons' own fill stands out on it. It reaches out as
    // far as the row's highlight (MenuRow's reach), so the open row's hover stays inside it
    Rectangle {
        anchors { fill: parent; leftMargin: -row.reach; rightMargin: -row.reach }
        radius: 5
        color: peer.open ? Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.10) : "transparent"
    }

    Item {
        id: top
        width: parent.width
        height: row.height
        // Dimmed when offline; the copy button beside it, not in it, keeps its full colour
        MenuRow {
            id: row
            width: parent.width
            icon: /^(ios|android)$/i.test(peer.modelData.os || "") ? "smartphone" : /mac/i.test(peer.modelData.os || "") ? "laptop" : "server"
            label: peer.modelData.host
            detail: peer.copied ? "copied" : peer.modelData.ip
            reserve: copy.reserve
            opacity: peer.modelData.online ? 1 : 0.5
            interactive: peer.actions.length > 0
            function navActivate() { peer.menu.toggleRow(peer.key) }   // a key: no wait (mouseOk)
            onClicked: if (peer.menu.mouseOk()) navActivate()
        }
        TailscaleCopy { id: copy; menu: peer.menu; ip: peer.modelData.ip; row: row }
    }

    // The buttons under the open row: small pills as wide as their text, in line with its name. A press closes nothing:
    // Terminal and Screen's ✕ close the menu themselves, and Wake and Screen stay on their dots, in the button's place,
    // so nothing moves (Screen's window closes the menu once it opens). They wrap onto a second line when they don't fit the menu's width
    // (a long name's)
    Flow {
        id: buttons
        visible: peer.open
        y: top.height
        x: 30   // the row's label: its icon and gap
        width: peer.width - x - 8
        spacing: 8
        Repeater {
            model: peer.open ? peer.actions : []
            delegate: MenuButton {
                required property var modelData
                readonly property string actionId: modelData.id   // for the test
                readonly property bool waiting: modelData.id === "wake" && peer.waking
                                                || modelData.id === "screen" && peer.connecting
                size: 28
                // While it waits, the width its text had, so the dots don't shrink it and nothing beside it moves
                property real restWidth: 0
                onContentWidthChanged: if (!busy) restWidth = contentWidth
                width: (busy ? restWidth : contentWidth) + 26   // 13 px at each side
                icon: waiting ? "" : modelData.icon
                label: waiting ? "" : modelData.label
                busy: waiting
                usable: !busy
                function navActivate() { if (usable) peer.act(modelData.id) }   // a key: no wait (mouseOk)
                onClicked: if (peer.menu.mouseOk()) peer.act(modelData.id)
                trailIcon: modelData.trail ? "x" : ""
                trailLabel: "Disconnect"
                function trailNavActivate() { if (usable) peer.act("close") }
                onTrailClicked: if (peer.menu.mouseOk()) peer.act("close")
            }
        }
    }
}

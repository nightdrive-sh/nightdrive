import QtQuick
import Quickshell

// Wi-Fi: on/off, network list, connecting (asks for a password for new secured networks). The wired profiles
// (WiredProfiles.qml) below it when there are two or more; without a Wi-Fi device only the cable and those.
// WifiState.qml reads and sets it, as for the launcher's Settings › Wi-Fi.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 8

    WifiState {
        id: wifi
        wired: true
        onTurned: TopBar.refresh("wifi")
        onPasswordNeeded: ssid => askFor = askFor === ssid ? "" : ssid
    }
    Component.onCompleted: wifi.open()
    // The typed password lives here, not in the field: a changed list rebuilds its rows, and the field with them
    property string pwText: ""
    Connections { target: wifi; function onAskForChanged() { m.pwText = "" } }
    signal close()

    readonly property bool wifiUp: wifi.on && wifi.activeNet !== null
    readonly property var otherNets: wifi.nets.filter(n => !n.active)
    // No Wi-Fi device (a VM, a PC on a cable): no toggle, no search, only the cable and its profiles
    readonly property bool hasWifi: wired.hasWifi
    readonly property bool wifiShown: wired.ready && hasWifi

    // Shown values roll towards the measured ones over the second until the next reading (no jumps)
    property real rxShown: wifi.rxRate
    property real txShown: wifi.txRate
    Behavior on rxShown { NumberAnimation { duration: 950; easing.type: Easing.OutCubic } }
    Behavior on txShown { NumberAnimation { duration: 950; easing.type: Easing.OutCubic } }

    // Forget needs a second click within 4 s
    property string forgetArmed: ""
    Timer { id: forgetDisarm; interval: 4000; onTriggered: m.forgetArmed = "" }
    function forget(ssid) {
        if (m.forgetArmed !== ssid) { m.forgetArmed = ssid; forgetDisarm.restart(); return }
        m.forgetArmed = ""
        wifi.forget(ssid)
    }

    // An IP line under the network's name: a click copies the address (wl-copy). Under the mouse a faint background and a
    // copy icon after it; a check for a moment once copied.
    component CopyLine: Rectangle {
        id: cl
        property string icon
        property string text
        property string value                     // what a click copies; "" = nothing to copy yet
        property bool copied: false
        visible: m.wifiUp
        x: 24                                     // the text stays under the network's name (30) with 6 px padding
        width: line.width + 12
        height: line.height + 4
        radius: 4
        color: area.containsMouse && !MenuPointer.pointerAway && value !== "" ? Theme.hover : "transparent"
        Row {
            id: line
            x: 6
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6
            Text { text: Icons.g(cl.icon); color: Theme.accent; font { family: Icons.family; pixelSize: 13 } anchors.verticalCenter: parent.verticalCenter }
            Text { text: cl.text; color: cl.value !== "" ? Theme.text : Theme.dim; font { family: Theme.font; pixelSize: Theme.size.small } }
            Text {
                text: Icons.g(cl.copied ? "check" : "copy")
                opacity: cl.copied || (area.containsMouse && cl.value !== "") ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 120 } }
                color: cl.copied ? Theme.accent : Theme.dim
                font { family: Icons.family; pixelSize: 12 }
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: cl.value !== "" ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: { if (cl.value === "") return; Quickshell.execDetached(["wl-copy", cl.value]); cl.copied = true; copiedTimer.restart() }
        }
        Timer { id: copiedTimer; interval: 1500; onTriggered: cl.copied = false }
    }

    MenuHeader {
        width: parent.width
        title: wifi.onCable || !m.hasWifi ? "Network" : "Wi-Fi"
        subtitle: wifi.onCable && m.hasWifi ? "Wi-Fi" : ""   // what the toggle turns on and off
        showToggle: m.hasWifi
        checked: wifi.on
        onToggled: wifi.toggle()
    }

    // A chip whose firmware stopped answering (#5472): the toggle above can't bring it back, a reset can
    // Also with no Wi-Fi device: a reset that didn't take leaves the chip without its driver, so without an interface
    WifiStuck { id: stuckWatch; watching: wired.ready && (!m.hasWifi || (wifi.on && !m.wifiUp)) }
    MenuNote {
        visible: stuckWatch.stuck
        width: parent.width
        variant: "warning"
        text: "The Wi-Fi chip stopped answering, and turning Wi-Fi off and on won't help. A reset starts it again."
    }
    MenuButton {
        visible: stuckWatch.stuck
        width: parent.width
        icon: "rotate-ccw"
        label: "Reset Wi-Fi"
        busy: stuckWatch.resetting
        onClicked: stuckWatch.reset()
    }

    // A cable in use first: Ethernet with its link speed, throughput, public and local IP. Wi-Fi below it is the standby.
    MenuRow {
        visible: wifi.onCable
        width: parent.width
        icon: "cable"
        label: "Ethernet"
        detail: !wifi.primary.speed ? "" : wifi.primary.speed >= 1000 ? (wifi.primary.speed / 1000) + " Gb/s" : wifi.primary.speed + " Mb/s"
        interactive: false
        iconFilled: true
    }
    Rates { visible: wifi.onCable }
    CopyLine {
        visible: wifi.onCable
        icon: "globe"
        text: wifi.publicIp !== "" ? wifi.publicIp : (wifi.ipFailed ? "public IP unavailable" : "…")
        value: wifi.publicIp
    }
    CopyLine {
        visible: wifi.onCable
        icon: "router"
        text: wifi.primary.ip || "…"
        value: wifi.primary.ip || ""
    }
    Item { visible: wifi.onCable && m.wifiUp; width: 1; height: 6 }

    // Connected network at the top (an information row), throughput and public IP below it, then Disconnect and Forget.
    // Behind a cable only its own link: the traffic and the public IP are the cable's.
    MenuRow {
        visible: m.wifiUp
        width: parent.width
        icon: wifi.sigIcon(wifi.activeNet ? wifi.activeNet.signal : 0)
        label: wifi.activeSsid
        detail: wifi.onCable ? "standby" : ""
        interactive: false
        iconFilled: !wifi.onCable   // connected and in use (as in macOS: no highlighted row)
    }
    Rates { visible: m.wifiUp && !wifi.onCable }
    component Rates: Row {
        leftPadding: 30   // under the network's name (icon 20 + gap 10)
        spacing: 18
        Row {
            spacing: 6
            Text { text: Icons.g("arrow-down"); color: Theme.accent; font { family: Icons.family; pixelSize: 13 } anchors.verticalCenter: parent.verticalCenter }
            Text { text: wifi.fmtRate(m.rxShown); color: Theme.text; font { family: Theme.font; pixelSize: Theme.size.small } }
        }
        Row {
            spacing: 6
            Text { text: Icons.g("arrow-up"); color: Theme.accent; font { family: Icons.family; pixelSize: 13 } anchors.verticalCenter: parent.verticalCenter }
            Text { text: wifi.fmtRate(m.txShown); color: Theme.text; font { family: Theme.font; pixelSize: Theme.size.small } }
        }
    }
    CopyLine {
        visible: m.wifiUp && !wifi.onCable
        icon: "globe"
        text: wifi.publicIp !== "" ? wifi.publicIp : (wifi.ipFailed ? "public IP unavailable" : "…")
        value: wifi.publicIp
    }
    CopyLine {     // local IP and how long the router takes to answer (slow here = the Wi-Fi, not the internet)
        icon: "router"
        text: wifi.localLine
        value: wifi.link.ip || ""
    }
    Row {      // the link: 6 GHz · Wi-Fi 6E · 1.9 Gb/s
        visible: m.wifiUp
        leftPadding: 30
        spacing: 6
        Text { text: Icons.g("radio-tower"); color: Theme.accent; font { family: Icons.family; pixelSize: 13 } anchors.verticalCenter: parent.verticalCenter }
        Text { text: wifi.linkLine; color: Theme.dim; font { family: Theme.font; pixelSize: Theme.size.small } }
    }
    Item { visible: m.wifiUp; width: 1; height: 6 }   // extra space between the statistics and Disconnect
    MenuButton {
        visible: m.wifiUp
        width: parent.width
        icon: "unplug"
        label: "Disconnect"
        busy: wifi.connecting === wifi.activeSsid
        onClicked: wifi.activate(wifi.activeNet)
    }
    MenuButton {      // unlike Disconnect, also deletes the saved password: the network won't connect again by itself
        visible: m.wifiUp
        width: parent.width
        icon: "trash-2"
        danger: m.forgetArmed === wifi.activeSsid
        label: m.forgetArmed === wifi.activeSsid ? "Click again to forget" : "Forget network"
        onClicked: m.forget(wifi.activeSsid)
    }

    Item {      // the dots at the right edge, like the toggle above them
        visible: m.wifiShown && wifi.on && wifi.nets.length === 0 && !stuckWatch.stuck   // a wedged chip finds none
        width: parent.width
        height: searching.height
        MenuNote {
            id: searching
            text: "Searching for networks"
        }
        BusyDots { anchors.right: parent.right; y: (searching.height - height) / 2 + 1 }
    }
    MenuNote {
        visible: m.wifiShown && !wifi.on
        text: "Wi-Fi is off"
    }

    MenuNote {
        visible: wired.ready && !m.hasWifi && !wifi.onCable
        text: "Not connected"
    }

    MenuSection { visible: m.wifiShown && wifi.on && m.otherNets.length > 0; apart: wifi.activeNet !== null; title: wifi.activeNet ? "Other networks" : "Networks" }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: m.otherNets.slice(0, 8)
            delegate: Column {
                id: item
                required property var modelData
                width: parent.width
                spacing: 4

                MenuRow {
                    width: parent.width
                    icon: wifi.sigIcon(item.modelData.signal)
                    label: item.modelData.ssid
                    active: item.modelData.active
                    busy: wifi.connecting === item.modelData.ssid
                    detail: item.modelData.known && !item.modelData.active ? "saved" : ""
                    checkIcon: item.modelData.active ? "check" : (item.modelData.secure ? "lock" : "")
                    checkIconSize: 13
                    onClicked: wifi.activate(item.modelData)
                }

                // Password field for a new secured network
                Rectangle {
                    visible: wifi.askFor === item.modelData.ssid
                    width: parent.width
                    height: visible ? 36 : 0
                    radius: 8
                    color: Theme.hover
                    border.color: Theme.border
                    TextInput {
                        id: pw
                        clip: true      // a long password scrolls inside it, not out over Connect (#5899)
                        anchors { left: parent.left; right: go.left; leftMargin: 12; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        echoMode: TextInput.Password
                        color: Theme.text
                        selectionColor: Theme.sel
                        font { family: Theme.font; pixelSize: Theme.size.body }
                        focus: parent.visible
                        onVisibleChanged: if (visible) forceActiveFocus()
                        Component.onCompleted: if (parent.visible) { text = m.pwText; forceActiveFocus() }
                        onTextChanged: if (parent.visible) m.pwText = text
                        onAccepted: if (text !== "") wifi.connectTo(item.modelData.ssid, text)
                        Text {
                            visible: pw.text === ""
                            text: "Password"
                            color: Theme.dim
                            font: pw.font
                        }
                    }
                    Text {
                        id: go
                        anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        text: "Connect"
                        color: pw.text === "" ? Theme.dim : Theme.accent
                        font { family: Theme.font; pixelSize: Theme.size.small }
                        MouseArea { cursorShape: Qt.PointingHandCursor; anchors.fill: parent; onClicked: if (pw.text !== "") wifi.connectTo(item.modelData.ssid, pw.text) }
                    }
                }
            }
        }
    }

    MenuNote {
        visible: wifi.message !== ""
        variant: "danger"
        text: wifi.message
    }

    WiredProfiles {
        id: wired
        width: parent.width
        apart: wifi.onCable || m.wifiShown
    }

    MenuButton {
        width: parent.width
        gap: 10   // no divider above it: the room sets it apart
        icon: "settings"
        label: "Network settings…"
        onClicked: { Quickshell.execDetached(["nm-connection-editor"]); m.close() }   // all of NetworkManager's settings (IP, DNS, VPN)
    }
}

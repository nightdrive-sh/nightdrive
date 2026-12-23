import QtQuick
import Quickshell
import qs

// Tailscale: on/off, this machine and the other machines on the network, online and offline. A click on a machine opens
// its row with the buttons for what can be done there (#5056, TailscalePeer.qml): Terminal, `ssh MACHINE` by its MagicDNS
// name (the user name is ssh's own: the local one, or ~/.ssh/config's User), on one's own online computers; Wake on an
// offline one `nightdrive wake` has learned. Over them, Screens: the computers whose screen can be shown in a window
// here (TailscaleScreens.qml, #5827). One row is open at a time, none when the menu opens, and Esc closes it
// before the menu. The copy button at each row's right edge copies its IP address; a row with nothing else to do
// (a phone, another user's machine) doesn't open.
// A shared tailnet: other users' machines wait behind a closed row with their owner's name.
// On/off requires running this once: sudo tailscale set --operator=$USER
// Not logged in (a new install): Log in starts the login and opens its link in the browser (./login).
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 8
    readonly property int preferredWidth: 340   // room for the buttons side by side under an open row (TailscalePeer.qml)

    // Read and set by TailscaleState.qml, as for the launcher's Settings › Tailscale
    readonly property bool running: ts.running
    readonly property bool needsLogin: ts.needsLogin
    readonly property string selfIp: ts.selfIp
    readonly property string selfName: ts.selfName
    readonly property var peers: ts.peers
    readonly property var others: ts.others
    TailscaleState { id: ts }
    property string openOwner: ""    // the other user whose machines are shown
    property bool offlineOpen: false // the offline machines wait behind a closed row, as other users' do
    property string copied: ""
    property string openPeer: ""     // the machine whose row is open (TailscalePeer's key), "" for none
    property var openRow: null       // its row (set by it, made anew too), which the arrows come back to when Esc closes it
    // A click that opens or closes something moves the rows under it: the second press of a double click would land on
    // whatever came under the pointer (a Terminal button). Till a double click's time has passed, clicks wait (mouseOk)
    property bool settling: false
    signal close()

    function toggleRow(key) {
        m.openPeer = m.openPeer === key ? "" : key
        m.settle()
    }
    function settle() { m.settling = true; settleTimer.restart() }
    // A mouse click may act. Keys don't ask (the rows' navActivate goes past it): Enter is aimed at what is selected now.
    // Not MenuPointer.pointerAway, which a key leaves on till the mouse moves, and a double click doesn't move it
    function mouseOk() { return !m.settling }
    // Esc (shell.qml): an open row closes first, its row selected again; false when nothing open is shown (a row that
    // went away with its section or lost its buttons clears openRow, TailscalePeer.qml), and the menu closes
    function navEscape() {
        if (m.openPeer === "" || !m.openRow) { m.openPeer = ""; return false }
        const row = m.openRow
        m.openPeer = ""
        m.openRow = null
        return row || true
    }

    function toggle() {
        if (m.needsLogin && !m.running) m.login()   // tailscale up would only wait for the login
        else ts.toggle()
    }
    // Detached, with its error as a notification: the browser takes the focus and the menu closes
    function login() {
        Quickshell.execDetached(["bash", "-c", 'msg=$("$1") || notify-send Tailscale "$msg"', "_",
                                 Qt.resolvedUrl("login").toString().replace(/^file:\/\//, "")])
        m.close()
    }
    // ssh exits 255 when it couldn't connect: the terminal stays open on its error until a key, else it closes on logout
    function ssh(host) {
        Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/terminal", "--", "bash", "-c",
                                 'ssh "$1"; [ $? = 255 ] && read -rsn1 -p "Press a key to close"', "_", host])
        m.close()
    }
    // Where ssh makes sense: an online computer, not a phone or a tablet (Tailscale's OS: iOS covers the iPad)
    function sshable(p) { return p.online && p.host !== "" && !/^(ios|android|tvos)$/i.test(p.os || "") }
    function copy(ip) {
        Quickshell.execDetached(["wl-copy", ip])
        m.copied = ip
        copiedTimer.restart()
    }
    Component.onCompleted: { WakeMachines.read(); ConnectScreens.read() }
    Connections { target: ConnectScreens; function onOpened() { m.close() } }
    // The screens too: one opened or closed elsewhere, a computer that came on or went off meanwhile
    Timer { interval: 3000; repeat: true; running: true; onTriggered: ConnectScreens.poll() }
    Timer { id: copiedTimer; interval: 1500; onTriggered: m.copied = "" }
    Timer { id: settleTimer; interval: Qt.styleHints.mouseDoubleClickInterval; onTriggered: m.settling = false }

    MenuHeader {
        width: parent.width
        title: "Tailscale"
        showToggle: true
        checked: m.running
        onToggled: m.toggle()
    }

    // This machine: nothing to open, only its copy button, in line with the other machines' ones
    MenuRow {
        id: selfRow
        visible: m.running && m.selfIp !== ""
        width: parent.width
        height: visible ? 34 : 0
        icon: "laptop-minimal-check"   // this machine, connected
        tinted: true
        interactive: false
        label: m.selfName
        detail: m.copied === m.selfIp ? "copied" : m.selfIp
        reserve: selfCopy.reserve
        TailscaleCopy { id: selfCopy; menu: m; ip: m.selfIp; row: selfRow }
    }
    MenuNote {
        visible: !m.running
        text: m.needsLogin ? "Not logged in" : "Tailscale is off"
    }
    MenuButton {
        visible: m.needsLogin && !m.running
        width: parent.width
        icon: "log-in"
        label: "Log in"
        onClicked: m.login()
    }

    TailscaleScreens { menu: m }

    // The other machines: online ones under their title, then offline ones (dimmed) behind a closed row
    Repeater {
        model: m.running ? [{ title: "Online", online: true }, { title: "Offline", online: false }] : []
        delegate: Column {
            id: sec
            required property var modelData
            readonly property var list: m.peers.filter(p => p.online === modelData.online)
            visible: list.length > 0
            width: m.width
            spacing: 2
            MenuSection { title: sec.modelData.title; bottomPadding: 4 }
            MenuRow {
                visible: !sec.modelData.online
                width: parent.width
                icon: "cloud-off"
                label: sec.list.length + (sec.list.length === 1 ? " offline device" : " offline devices")
                checkIcon: m.offlineOpen ? "chevron-down" : "chevron-right"
                checkIconSize: 13
                function navActivate() { m.offlineOpen = !m.offlineOpen; m.settle() }   // a key: no wait
                onClicked: if (m.mouseOk()) navActivate()
            }
            Repeater {
                model: sec.modelData.online || m.offlineOpen ? sec.list : []
                delegate: TailscalePeer { menu: m; width: sec.width }
            }
        }
    }

    // Other users' machines (a shared tailnet): one closed row per owner, a click opens it (one at a time)
    Column {
        visible: m.running && m.others.length > 0
        width: m.width
        spacing: 2
        MenuSection { title: "Other users"; bottomPadding: 4 }
        Repeater {
            model: m.running ? m.others : []
            delegate: Column {
                id: other
                required property var modelData
                readonly property bool open: m.openOwner === modelData.owner
                width: m.width
                spacing: 2
                MenuRow {
                    width: parent.width
                    icon: "user-round"
                    label: other.modelData.owner
                    detail: other.modelData.peers.length + (other.modelData.peers.length === 1 ? " device" : " devices")
                    checkIcon: other.open ? "chevron-down" : "chevron-right"
                    checkIconSize: 13
                    function navActivate() { m.openOwner = other.open ? "" : other.modelData.owner; m.settle() }
                    onClicked: if (m.mouseOk()) navActivate()
                }
                Repeater {
                    model: other.open ? other.modelData.peers : []
                    delegate: TailscalePeer { menu: m; width: other.width; sshAllowed: false }
                }
            }
        }
    }

    MenuNote {
        visible: ts.message !== ""
        variant: "danger"
        text: ts.message
    }

    MenuButton {
        width: parent.width
        gap: 10   // no divider above it: the room sets it apart
        icon: "external-link"
        label: "Admin console"
        onClicked: { Quickshell.execDetached(["xdg-open", "https://login.tailscale.com/admin/machines"]); m.close() }
    }
}

import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.kit

// One VM's page: a header level with the sidebar's title (its name and state), the buttons for what it can do now, what
// it has (memory, CPUs, disk, the ISO in its drive, `ssh NAME` to copy), and its snapshots (SnapshotList.qml). The
// questions it asks go to the window's panels (askName, askConfirm).
Item {
    id: root
    required property QtObject c
    required property QtObject ctl
    property var vm: null
    property bool onePane: false        // a narrow window: the header's arrow goes back to the list
    property int headerHeight: 62       // as AppSidebar's, so the name lines up with the app's
    property int bottomInset: 0         // room kept at the foot (shell.qml's error line)
    signal askName(string title, string initial, var done)
    signal askConfirm(string question, string detail, string action, string glyph, var done)
    signal back()
    signal picked(string name)          // renamed: the window follows it to its new name
    signal settings()
    signal newVm()
    property real rowsTop: 0            // the sidebar's first row: the page's first line level with it (#3977)
    readonly property int indent: c.pad + 16     // Tasks' (#3977)

    // Its state (VmCtl.stateOf: garage-ctl's, or what the window has just asked of it). running: qemu is, booting and
    // shutting down too, so its display and Force off are there meanwhile
    readonly property string vmState: ctl.stateOf(vm)
    readonly property bool running: !!vm && vmState !== "stopped"
    readonly property bool stopping: vmState === "stopping"
    readonly property bool slow: stopping && !!vm.slow && !ctl.pending[vm.name]
    readonly property bool stopped: !!vm && vmState === "stopped"
    readonly property bool paused: vmState === "paused"

    // What the buttons and the keys do (shell.qml's s, ⇧S, p, ⇧P, Space)
    function act(args) { root.ctl.run(args) }
    function start() { if (root.stopped) root.ctl.power("start", root.vm.name) }
    // s: start a stopped one, else shut it down (again, while it is slow to go)
    function startStop() { if (root.stopped) start(); else shutDown() }
    // ⏎ o toggle (#4097): a window that shows goes out of sight with the VM running on (garage-ctl hide), else it comes forward
    readonly property bool shown: running && !!vm.shown
    function display() { if (root.running) root.act([root.shown ? "hide" : "display", root.vm.name]) }
    // Space toggles: a paused VM's CPUs stand still (its memory stays taken) until it resumes; not while it shuts down
    function pauseResume() {
        if (root.paused) root.ctl.power("resume", root.vm.name)
        else if (root.running && !root.stopping) root.ctl.power("pause", root.vm.name)
    }
    function shutDown() { if (root.running && (!root.stopping || root.slow)) root.ctl.power("stop", root.vm.name) }
    function forceOff() { if (root.running) root.ctl.power("kill", root.vm.name) }
    // ⇧P: the clipboard's text typed into it as keys, for an installer's console, which has no clipboard of its own
    // (#1872: garage-ctl type): by the layout a VM from an image got at its first boot, else a US one (#3658). ⇧P
    // again while it types stops it (VmCtl.type)
    function typeClipboard() {
        if (!root.running || root.paused) root.ctl.error = "Start " + root.vm.name + " to type into it"
        else root.ctl.type(root.vm.name)
    }
    // p: the clipboard's text onto its clipboard, through its guest agent, to paste there with its own keys (#3117:
    // garage-ctl clip). Its window getting the keyboard does the same by itself (overlay/ClipSync.qml), unless turned off
    function sendClipboard() {
        if (!root.running || root.paused) root.ctl.error = "Start " + root.vm.name + " to send it the clipboard"
        else root.act(["clip", root.vm.name, "--clipboard"])
    }
    function takeSnapshot() { snapshots.take() }
    function focusSnapshots() { snapshots.focusList() }
    readonly property bool snapshotsFocused: snapshots.focused
    // After a panel: the keys go back where they were, the snapshot list or the page
    function refocus() {
        if (snapshots.returnHere) { snapshots.returnHere = false; snapshots.focusList() } else root.forceActiveFocus()
    }
    // ⌘⌫: in the snapshot list the snapshot, as Del there; else the VM
    function deleteKey() { if (snapshots.focused) snapshots.removeCurrent(); else deleteVm() }
    // What changes the machine itself shows while it runs too: a click then says why it can't, at the page's foot
    function whenStopped(what) {
        if (!root.stopped) root.ctl.error = "Shut " + root.vm.name + " down first to " + what
        return root.stopped
    }
    // A new name, while it is stopped: its ssh name follows (garage-ctl rename-vm)
    function renameVm() {
        if (!root.whenStopped("rename it")) return
        const name = root.vm.name
        root.askName("Rename the machine", name, n => {
            if (n && n !== name) root.ctl.run(["rename-vm", name, n], () => root.picked(n))
        })
    }
    function deleteVm() {
        if (!root.whenStopped("delete it")) return
        const name = root.vm.name
        root.askName("Type " + name + " to delete it, its disk and its snapshots", "", n => { if (n === name) root.act(["delete", name]) })
    }

    ColumnLayout {
        visible: !!root.vm
        anchors.fill: parent
        spacing: 0

        // The header: the way back in one pane, the name, and its state on the right
        // Level with the sidebar's logo, 36 high, at Tasks' indent, with no line under it (#3977, as Notes')
        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: root.c.top - (root.c.compact ? 0 : 2) - 7
            Layout.preferredHeight: 36
            Layout.leftMargin: root.indent
            Layout.rightMargin: root.indent
            spacing: 10
            AppIconButton {
                visible: root.onePane
                Layout.leftMargin: -16
                implicitWidth: 40; implicitHeight: 40; radius: 8
                c: root.c; glyph: "arrow-left"; glyphSize: 17; tip: "VMs"; keys: "Esc"
                onClicked: root.back()
            }
            Text {
                // Whole pixels: the layout rounds a fractional width down, and the name lost its last letters to "…"
                Layout.maximumWidth: Math.ceil(implicitWidth)
                Layout.preferredWidth: Math.ceil(implicitWidth)
                Layout.fillWidth: true
                elide: Text.ElideRight
                text: root.vm ? root.vm.name : ""
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
            }
            // Renaming, beside the name it changes
            AppIconButton {
                visible: !!root.vm
                implicitWidth: 36; implicitHeight: 36; radius: 18
                c: root.c; glyph: "pencil"; glyphSize: 15; tip: "Rename"; keys: "r"
                onClicked: root.renameVm()
            }
            Item { Layout.fillWidth: true }
            StateLine { c: root.c; vmState: root.vm ? root.vmState : "stopped"; slow: root.slow }
            // New machine at the top right, as Notes' New note and Tasks' New task (#3977)
            AppButton {
                visible: !root.onePane
                Layout.leftMargin: 12
                c: root.c; large: true; glyph: "plus"; label: "New machine"; tip: "A new virtual machine"; keys: "n"
                onClicked: root.newVm()
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: root.indent; Layout.rightMargin: root.indent
            // The first buttons' top level with the sidebar's first row (Deck's and Notes', #3977)
            Layout.topMargin: Math.max(12, root.rowsTop - (root.c.top - (root.c.compact ? 0 : 2) - 7 + 36))
            Layout.bottomMargin: 28 + root.bottomInset
            spacing: 22

            // What it can do now: the likeliest first and strong. Over what follows, which would draw over their tips, and
            // the tips start at the buttons' left edge, as they sit at the page's left (the page clips)
            Flow {
                Layout.fillWidth: true
                z: 1
                spacing: 8
                AppButton {
                    large: true
                    c: root.c; glyph: "play"; label: "Start"; strong: true; keys: "s"; tip: "Start it in a window"; tipAlign: "left"
                    visible: root.stopped
                    onClicked: root.start()
                }
                AppButton {
                    large: true
                    c: root.c; glyph: root.shown ? "monitor-off" : "monitor"; label: root.shown ? "Hide display" : "Show display"
                    strong: !root.stopping && !root.paused; keys: "⏎"; tipAlign: "left"
                    tip: root.shown ? "Out of sight, the VM running on" : "Bring its window forward"
                    visible: root.running
                    onClicked: root.display()
                }
                AppButton {
                    large: true
                    c: root.c; glyph: root.paused ? "play" : "pause"; label: root.paused ? "Resume" : "Pause"
                    strong: root.paused; keys: "Space"; tipAlign: "left"
                    tip: root.paused ? "Go on where it stopped" : "Stop its CPUs where they are"
                    visible: root.running && !root.stopping
                    onClicked: root.pauseResume()
                }
                AppButton {
                    large: true
                    c: root.c; glyph: "power"; label: root.slow ? "Ask again" : "Shut down"; keys: "s"; tipAlign: "left"
                    tip: root.slow ? "It hasn't gone down yet" : "Ask it to power off"
                    visible: root.running && (!root.stopping || root.slow)
                    onClicked: root.shutDown()
                }
                AppButton {
                    large: true
                    c: root.c; glyph: "square"; label: "Force off"; strong: root.slow; keys: "⇧S"; tip: "Pull the plug"; tipAlign: "left"
                    visible: root.running
                    onClicked: root.forceOff()
                }
                AppButton {
                    large: true
                    c: root.c; glyph: "settings"; label: "Settings"; keys: "⌘,"; tip: "Memory, CPUs, disk, ISO"; tipAlign: "left"
                    onClicked: root.settings()
                }
            }

            // What is broken in it (garage-ctl list's error): the other VMs are as they were
            Text {
                Layout.fillWidth: true
                visible: !!root.vm && !!root.vm.error
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: visible ? root.vm.name + " is broken: " + root.vm.error : ""
                color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.body
            }

            // What it has, a label and its value a line each (what a broken one can't tell is left out)
            Column {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: !root.vm ? [] : [
                        { k: "Memory", v: root.vm.mem ? (root.vm.mem / 1024) + " GB" : "" },
                        { k: "CPUs", v: root.vm.cpus ? String(root.vm.cpus) : "" },
                        { k: "Disk", v: root.vm.disk || !root.vm.error ? root.vm.disk + " GB" + (root.vm.used !== undefined ? "  ·  " + root.vm.used + " GB in use" : "") : "" },
                        { k: "ISO", v: root.vm.iso ? root.vm.iso.split("/").pop() : "", eject: true },
                        { k: "SSH", v: root.vm.ssh ? "ssh " + root.vm.name : "", copy: true,
                          note: "port " + root.vm.ssh + (root.vm.user ? "  ·  user " + root.vm.user : "") }
                    ].filter(r => r.v !== "")
                    delegate: Row {
                        id: info
                        required property var modelData
                        spacing: 0
                        height: 22
                        Text {
                            width: 96; anchors.verticalCenter: parent.verticalCenter
                            text: info.modelData.k
                            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.body
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, root.width - 56 - 96 - 34)
                            elide: Text.ElideMiddle
                            rightPadding: info.modelData.eject || info.modelData.copy ? 6 : 0
                            text: info.modelData.v
                            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
                        }
                        // The ISO comes out while it is stopped, so it boots from its disk from then on
                        AppIconButton {
                            visible: !!info.modelData.eject
                            anchors.verticalCenter: parent.verticalCenter
                            c: root.c; glyph: "eject"; glyphSize: 12; tip: "Eject: boot from the disk from now on"
                            onClicked: if (root.whenStopped("eject the ISO")) root.act(["eject", root.vm.name])
                        }
                        // The ssh command to the clipboard: ~/.ssh/config.d/garage knows its port and user
                        AppIconButton {
                            id: copyBtn
                            property bool copied: false
                            visible: !!info.modelData.copy
                            anchors.verticalCenter: parent.verticalCenter
                            c: root.c; glyph: copied ? "check" : "copy"; glyphSize: 12; tip: "Copy"
                            onClicked: { Quickshell.execDetached(["wl-copy", "--", info.modelData.v]); copied = true; copiedTimer.restart() }
                            Timer { id: copiedTimer; interval: 1500; onTriggered: copyBtn.copied = false }
                        }
                        Text {
                            visible: !!info.modelData.note
                            anchors.verticalCenter: parent.verticalCenter
                            leftPadding: 8
                            text: info.modelData.note || ""
                            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.body
                        }
                    }
                }
            }

            SnapshotList {
                id: snapshots
                Layout.topMargin: 6
                Layout.fillWidth: true
                c: root.c
                ctl: root.ctl
                vm: root.vm
                stopped: root.stopped
                onAskName: (title, initial, done) => root.askName(title, initial, done)
                onAskConfirm: (question, detail, action, glyph, done) => root.askConfirm(question, detail, action, glyph, done)
                onLeave: root.forceActiveFocus()
            }
            Item { Layout.fillHeight: true }
        }
    }
}

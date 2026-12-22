import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Garage, Nightdrive's window of virtual machines: qemu/KVM VMs in the sidebar, the picked one's page beside it;
// bin/garage-ctl does the work. This file holds the window together: which VM shows, the narrow window's turns, the
// panels that ask, and the keys (their sheet: KeyHelp.qml).
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Garage"
        implicitWidth: 880
        implicitHeight: 600
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        VmCtl { id: ctl }
        Images { id: images; ctl: ctl; onMade: name => win.pick(name) }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        property string picked: ""
        readonly property int index: Math.max(0, ctl.vms.findIndex(v => v.name === picked))
        readonly property var vm: ctl.vms.length ? ctl.vms[index] : null
        property bool showNew: false
        property bool showSettings: false
        function step(d) { pickAt(index + d) }
        function pickAt(i) { if (ctl.vms.length) picked = ctl.vms[Math.max(0, Math.min(ctl.vms.length - 1, i))].name }
        // g starts a pair on the page, as in every Nightdrive app: gg the first VM (⇧G the last)
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }

        // Narrow windows: below onePaneMax the list and the page take turns, as in Deck: Esc on the page shows the list,
        // a click or Enter on a VM its page. ⌘B shows and hides the sidebar, in a wide window too.
        readonly property int onePaneMax: 640
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null            // ⌘B's, in a wide window
        property bool listOpen: false               // in one pane: the list shows instead of the page
        readonly property bool sidebarShown: onePane ? listOpen : sidebarChoice !== null ? sidebarChoice : true
        onOnePaneChanged: listOpen = false
        function toggleSidebar() { if (onePane) listOpen = !listOpen; else sidebarChoice = !sidebarShown }
        function pick(name) { picked = name; listOpen = false }

        // The yes-or-no panel's question (restoring or deleting a snapshot) and what to do on yes
        property var confirmDone: null
        function confirm(question, detail, action, glyph, done) {
            confirmPanel.question = question; confirmPanel.detail = detail
            confirmPanel.action = action; confirmPanel.glyph = glyph
            confirmDone = done
        }
        function confirmed(ok) { const d = confirmDone; confirmDone = null; if (ok && d) d(); page.refocus() }

        IpcHandler {
            target: "garage"
            function newVm(): void { win.showNew = true }
            function pick(name: string): void { win.picked = name }
        }

        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: win.showNew = true }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.toggleSidebar() }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: if (win.vm) win.showSettings = !win.showSettings }
        // ⌘⌫ comes as Meta+Backspace (keyd or bindings.lua, #4806). In a field it is off: ⌘⌫ (to the line's start) and
        // ⌥⌫, which comes as Ctrl+Backspace (keyd) and deletes a word, are the field's own there (the kit's TextKeys,
        // #5091). Held, it acts once
        Shortcut {
            enabled: !TextKeys.typing(page.Window.activeFocusItem)
            sequences: ["Ctrl+Backspace", "Meta+Backspace"]; autoRepeat: false
            onActivated: page.deleteKey()
        }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            // ? and Ctrl+? show the keys, as in Mail and Deck: what the page and the snapshot list leave alone comes here
            Keys.onPressed: e => sheet.pressed(e)
            AppPointer { c: win.look }      // the pointer hides the keys' frame

            VmSidebar {
                id: sidebar
                visible: win.sidebarShown
                newShown: win.onePane       // else New machine is the page's button at the top right (#3977)
                Layout.preferredWidth: win.onePane ? -1 : 200
                Layout.fillWidth: win.onePane
                c: win.look
                ctl: ctl
                images: images
                current: win.vm ? win.vm.name : ""
                active: page.activeFocus && !page.snapshotsFocused
                onPicked: name => win.pick(name)
                onNewVm: win.showNew = true
            }
            // While the list shows in one pane the page is there at no width: it keeps the keyboard, so the arrows still
            // move between the VMs, as in Deck
            VmPage {
                id: page
                Layout.preferredWidth: win.onePane && win.listOpen ? 0 : -1
                Layout.fillWidth: !(win.onePane && win.listOpen)
                Layout.fillHeight: true
                clip: true
                c: win.look
                ctl: ctl
                vm: win.vm
                onePane: win.onePane
                rowsTop: sidebar.contentTop
                onNewVm: win.showNew = true
                focus: true
                onBack: win.listOpen = true
                onSettings: win.showSettings = true
                onPicked: name => win.pick(name)
                bottomInset: note.visible ? note.height + 16 : 0
                onAskName: (title, initial, done) => namePanel.ask(title, initial, done)
                onAskConfirm: (question, detail, action, glyph, done) => win.confirm(question, detail, action, glyph, done)

                EmptyState {
                    visible: ctl.loaded && ctl.vms.length === 0
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 48, 420)
                    c: win.look
                    onNewVm: win.showNew = true
                }

                AppNote {
                    id: note
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.margins: 20
                    c: win.look
                    text: ctl.error
                    onDismissed: ctl.error = ""
                }

                // The page's keys (KeyHelp.qml lists them); the snapshot list takes its own first, while it has focus
                Keys.onPressed: e => {
                    const k = e.key, v = win.vm
                    win.look.moved(e)              // Tab and the arrows show the keys' frame (AppPointer)
                    if (sheet.shown) { sheet.shown = false; e.accepted = true; return }
                    const plain = !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier))
                    if (win.gPending) {
                        win.gPending = false; gTimer.stop()
                        if (e.text === "g") { win.pickAt(0); e.accepted = true; return }
                    }
                    // The page's keys are the sidebar's (it shows them active): j k move between the VMs; l → go to the
                    // snapshots (Tab), whose h ← come back; in a narrow window h ← show the VMs, l → the page (#4129)
                    // Ctrl ↑ ↓ too, from the snapshots, which keep the keys if the VM has some. No other key with ⌘ or Ctrl
                    // held is its letter's: ⌘S started the VM or shut it down (#5667)
                    if (!plain && k !== Qt.Key_Down && k !== Qt.Key_Up) return
                    if (k === Qt.Key_Down || k === Qt.Key_J || k === Qt.Key_Up || k === Qt.Key_K) {
                        win.step(k === Qt.Key_Down || k === Qt.Key_J ? 1 : -1)
                        if (win.vm && !win.vm.snapshots.length) page.forceActiveFocus()
                    }
                    else if (k === Qt.Key_Home) win.pickAt(0)
                    else if (k === Qt.Key_End || e.text === "G") win.pickAt(ctl.vms.length - 1)
                    else if (e.text === "g") { win.gPending = true; gTimer.restart() }
                    // 1–9: the sidebar's VMs by their place (#4130), from the snapshots too (their keys come on here)
                    else if (e.text.length === 1 && e.text >= "1" && e.text <= "9") {
                        const vm = ctl.vms[Number(e.text) - 1]
                        if (vm) { win.pick(vm.name); page.forceActiveFocus() }
                    }
                    else if (win.onePane && !win.listOpen && (k === Qt.Key_Left || e.text === "h") && ctl.vms.length) win.listOpen = true
                    else if (win.onePane && win.listOpen && (k === Qt.Key_Right || e.text === "l")) win.listOpen = false
                    else if (k === Qt.Key_Right || e.text === "l") page.focusSnapshots()
                    else if (win.onePane && win.listOpen && (k === Qt.Key_Return || k === Qt.Key_Enter)) win.listOpen = false
                    else if (win.onePane && !win.listOpen && k === Qt.Key_Escape && ctl.vms.length) win.listOpen = true
                    else if (e.text === "n") win.showNew = true
                    else if (!v) return
                    // The letters every Nightdrive app shares (#4097): r renames, d deletes, p pastes (here: the clipboard
                    // into the VM); so power is s, the display ⏎ (opening it), pausing Space, as a player's
                    else if (e.text === "s") page.startStop()
                    else if (e.text === "S") page.forceOff()
                    else if (k === Qt.Key_Return || k === Qt.Key_Enter || e.text === "o") page.display()
                    else if (k === Qt.Key_Space) page.pauseResume()
                    else if (e.text === "t") page.takeSnapshot()
                    else if (e.text === "p") page.sendClipboard()
                    else if (e.text === "P") page.typeClipboard()
                    else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) page.focusSnapshots()
                    else if (e.text === "r" || k === Qt.Key_F2) page.renameVm()
                    else if (e.text === "d" || k === Qt.Key_Delete) page.deleteVm()
                    else return
                    e.accepted = true
                }
            }
        }

        NewVmPanel {
            behind: content
            visible: win.showNew
            c: win.look
            ctl: ctl
            images: images
            onDone: { win.showNew = false; page.forceActiveFocus() }
        }

        SettingsPanel {
            behind: content
            visible: win.showSettings && !!win.vm
            c: win.look
            ctl: ctl
            vm: win.vm
            stopped: page.stopped
            onDone: { win.showSettings = false; page.forceActiveFocus() }
            onDeleteVm: { win.showSettings = false; page.deleteVm() }
        }

        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            onClosed: page.refocus()
        }

        AppConfirm {
            id: confirmPanel
            behind: content
            visible: win.confirmDone !== null
            c: win.look
            onAnswered: ok => win.confirmed(ok)
        }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }

        // While ⇧P types (minutes for a long text): what it does, and Stop, as ⇧P again (#4805)
        AppToast { id: typingToast; c: win.look }
        Connections {
            target: ctl
            function onTypingChanged() {
                if (ctl.typing) typingToast.show("Typing into " + ctl.typing + "…  ⇧P stops it",
                                                 { sticky: true, action: "Stop", run: () => ctl.type(ctl.typing) })
                else typingToast.hide()
            }
        }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Garage, Nightdrive's window of virtual machines: qemu/KVM VMs in the sidebar, the picked one's page beside it;
// bin/garage-ctl does the work. This file holds the window together: which VM shows, the narrow window's turns, the
// panels that ask, and what the keys do (kit/AppKeys; their sheet: KeyHelp.qml).
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Garage"
        implicitWidth: 880
        implicitHeight: 600
        color: c.bg
        onClosed: { garageKeep.close(); Qt.quit() }     // the user's own close: the next start has the VM alone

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
        function pickAt(i) { if (ctl.vms.length) picked = ctl.vms[Math.max(0, Math.min(ctl.vms.length - 1, i))].name }
        // Ctrl ↑ ↓: from the snapshots too, which keep the keys if the VM has some
        function step(d) {
            pickAt(index + d)
            if (vm && !vm.snapshots.length) page.forceActiveFocus()
        }
        // 1–9: from the snapshots too, whose keys go to the VM
        function pickPlace(i) {
            if (!ctl.vms[i]) return
            pick(ctl.vms[i].name)
            page.forceActiveFocus()
        }
        // l → ⏎ in a narrow window's list show the VM's page. Else l → go to its snapshots, ⏎ o to its display, which is
        // what opening a VM is (#4097)
        function open(key) {
            if (onePane && listOpen && key !== "o") listOpen = false
            else if (key === "⏎" || key === "o") page.display()
            else page.focusSnapshots()
        }
        // A narrow window's page: back to the VMs
        function back() { if (onePane && ctl.vms.length) listOpen = true }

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

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }      // the pointer hides the keys' frame
            // The VMs' keys are the page's, which the sidebar shows as its own (inSidebar); the list is the snapshots
            AppKeys {
                id: keys
                app: "garage"
                c: win.look
                sheet: sheet; list: page.snapshotList.view
                inSidebar: !page.snapshotsFocused
                marks: false
                overPanel: ["settings", "sidebar"]      // ⌘, closes Settings too
                count: page.snapshotList.snaps.length; index: page.snapshotList.current
                onPicked: i => page.snapshotList.current = i
                navCount: ctl.vms.length; navIndex: win.index
                onNavPicked: i => win.pickAt(i)
                // A VM's key does nothing while there is none
                function ifVm(f) { return (...args) => win.vm ? f(...args) : keys.pass }
                readonly property var both: ({
                    views: i => win.pickPlace(i),
                    stepView: d => win.step(d),
                    sidebar: () => win.toggleSidebar()
                })
                readonly property var power: ({
                    s: ifVm(() => page.startStop()), "⇧S": ifVm(() => page.forceOff()),
                    Space: ifVm(() => page.pauseResume()),
                    t: ifVm(() => page.takeSnapshot()),
                    "⇧P": ifVm(() => page.typeClipboard())
                })
                does: Object.assign({
                    "new": () => win.showNew = true,
                    settings: ifVm(() => win.showSettings = !win.showSettings),
                    open: (row, i, key) => win.open(key),
                    back: () => page.snapshotList.leave(),
                    panes: () => page.snapshotList.leave(),
                    close: () => page.snapshotList.leave(),
                    rename: (row, i) => page.snapshotList.rename(i),
                    "delete": () => page.snapshotList.removeCurrent(),
                    // The clipboard goes into the VM with p; v and ⌘V are left free
                    paste: key => key === "p" ? page.sendClipboard() : keys.pass
                }, both)
                navDoes: Object.assign({
                    open: (i, key) => win.open(key),
                    back: () => win.back(),
                    panes: () => page.focusSnapshots(),     // never the kit's: it would go to an empty list
                    close: () => win.back(),
                    rename: ifVm(() => page.renameVm()),
                    "delete": ifVm(() => page.deleteVm()),
                    paste: ifVm((i, key) => key === "p" ? page.sendClipboard() : keys.pass)
                }, both)
                own: Object.assign({
                    "⏎": () => page.snapshotList.restore(page.snapshotList.current),
                    c: () => page.snapshotList.duplicate(page.snapshotList.current)
                }, power)
                navOwn: power
            }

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
        // Two fingers to the right, and the mouse's back button: as the arrow in the header (#6210)
        AppMouseNav { enabled: content.enabled; canBack: win.onePane && !win.listOpen && ctl.vms.length > 0; onBack: if (canBack) win.back() }
        Connections {
            target: ctl
            function onTypingChanged() {
                if (ctl.typing) typingToast.show("Typing into " + ctl.typing + "…  ⇧P stops it",
                                                 { sticky: true, action: "Stop", run: () => ctl.type(ctl.typing) })
                else typingToast.hide()
            }
        }
    }

    // Where the window is, over a restart, a crash and a reload on save (#5906)
    GarageKeep { id: garageKeep; win: win; ctl: ctl; snapshots: page.snapshotList }
    // kit/app.sh's restart: not the user's own close, so all of the place comes back
    IpcHandler { target: "leave"; function quit(): void { garageKeep.leave(); Qt.quit() } }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Actions.js" as Actions

// Controllers (#5756, #5353's plan): the devices at the left, the picked one drawn in the middle (DeviceView), and at the
// right the picked control's actions (Picker), below the drawing in a narrow window. The look is the demo's "side"
// (docs/demos/controllers). An action given counts at once: the service (../lib/service.py) follows the settings.
ShellRoot {
    // Where it was, over a restart, an update and a crash (the kit's AppPlace, #5906): the device, and each one's picked
    // control. After the user closed the window only the device stays. The devices are read first
    AppPlace {
        id: place
        name: "controllers"
        wait: true
        rest: ({ device: win.device ? win.device.id : "" })
        state: ({ device: win.device ? win.device.id : "", picked: win.picked })
        property var kept: null
        onLoaded: k => { kept = k || {}; putBack() }
        // A device that is gone leaves the first one, a control that is gone its device's first
        function putBack() {
            const k = kept
            if (!k || !store.devices.length) return
            kept = null
            win.at = Math.max(0, store.devices.findIndex(d => d.id === k.device))
            win.picked = Object.assign({}, k.picked)
            done()
        }
    }
    // `controllers restart` (kit/app.sh) asks this first: the place is written, and comes back whole
    IpcHandler { target: "leave"; function quit(): void { place.leave(); Qt.quit() } }
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Controllers"
        implicitWidth: 1400
        implicitHeight: 860
        color: c.bg
        onClosed: quit()
        // The user's own close: the next start has the device alone
        function quit() { place.close(); Qt.quit() }

        AppLook { id: c; compact: win.width < 900 }
        readonly property bool tight: width < 1100     // narrower panes beside the drawing, which needs the room
        readonly property QtObject look: c
        readonly property Item ctl: store             // for the Loader's component, where `store` is DeviceView's own
        KeyHelp { id: keyHelp }
        Store { id: store; onFailed: why => toast.show(why, { danger: true }) }

        property int at: 0                              // the device's place in the sidebar
        property var picked: ({})                       // a device's id → its picked control's
        readonly property var device: store.devices[at] || store.devices[0] || null
        readonly property int index: device ? Math.max(0, device.controls.findIndex(x => x.id === picked[device.id])) : -1
        readonly property var control: device ? device.controls[index] || null : null
        readonly property string where: device ? store.state(device.id) : ""
        readonly property bool stacked: width < 760     // the actions under the drawing

        function pick(id) { const p = Object.assign({}, picked); p[device.id] = id; picked = p }
        function step(dx, dy) {
            const i = Actions.nearest(device ? device.controls : [], index, dx, dy)
            if (i >= 0) pick(device.controls[i].id)
            return i >= 0
        }

        // Every change goes through here, so ⌘Z takes it back: undone holds [device, control, the action before], null
        // for one the control came with
        property var undone: []
        function give(action) {
            if (!control) return
            const before = store.before(device.id, control.id)
            if (action === before || action !== null && action === store.action(device.id, control.id)) return
            undone = undone.concat([[device, control, before]])
            store.put(device, control, action)
            say(device, control, "")
        }
        function say(d, x, again) {
            const e = store.entry(d.id, x.id)
            toast.show(x.name + ": " + (e ? e.name : "No action") + again, again ? {} : { action: "Undo", run: () => win.undo() })
        }
        function undo() {
            const u = undone[undone.length - 1]
            if (!u) return
            undone = undone.slice(0, -1)
            store.put(...u)
            at = Math.max(0, store.devices.findIndex(d => d.id === u[0].id))
            pick(u[1].id)
            say(u[0], u[1], " again")
        }

        readonly property string line: {
            if (!device) return ""
            const has = store.count(device) + " of " + device.controls.length + " controls have an action"
            return ({ owner: (store.live[device.id] || {}).owner + " has it. Your actions come back when it closes.",
                      held: "Free · " + has, off: "Off: nothing here works until you turn it on",
                      unread: "This computer can't read it: a part it needs is missing", absent: "Not connected · " + has, waiting: "Just connected · " + has })[where] || ""
        }

        IpcHandler {
            target: "controllers"
            // `controllers open CONTROL`: with that control picked, "launchkey-mk3 pad5" or pad5 alone
            function pick(device: string, control: string): void { wanted.set(device, control) }
        }
        // Asked for before the devices are read, as by the command that starts the window
        QtObject {
            id: wanted
            property var it: null
            function set(d, x) { it = [d, x]; take() }
            function take() {
                if (!it || !store.devices.length) return
                const i = store.devices.findIndex(d => (!it[0] || d.id === it[0]) && d.controls.some(k => k.id === it[1]))
                if (i >= 0) { win.at = i; win.pick(it[1]); keys.toList() }
                else toast.show("No control " + it[1], { danger: true })
                it = null
            }
        }
        Connections { target: store; function onDevicesChanged() { place.putBack(); wanted.take() } }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "controllers"
                c: win.look
                sheet: sheet; sidebar: nav; list: view
                onePaneMax: 900         // the drawing needs the room before the devices do
                navCount: store.devices.length; navIndex: win.at
                onNavPicked: i => win.at = i
                rows: win.device ? win.device.controls : []; index: win.index
                onPicked: i => win.pick(rows[i].id)
                marks: false
                navDoes: ({ quit: () => win.quit() })
                does: ({
                    quit: () => win.quit(),
                    // In the actions' search ↑ comes here (the field gives ↓ itself), on the drawing they are its directions
                    move: d => { if (picker.typing) picker.move(d); else win.step(0, d) },
                    open: (row, i, t) => { if (t === "l" || t === "→") win.step(1, 0); else win.start() },
                    back: () => win.step(-1, 0) ? undefined : keys.pass,
                    // Not the kit's `search`, whose ↓ and ⏎ go back to the list: here they pick from the actions under it
                    search: () => win.start(),
                    "delete": () => win.give(""),
                    undo: () => win.undo(),
                    reload: () => { store.load(); store.refresh() }
                })
            }

            AppSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : win.tight ? 212 : 240
                Layout.fillWidth: keys.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                title: "Controllers"
                headed: true
                AppNavSection { c: win.look; text: "Devices" }
                Repeater {
                    model: store.devices
                    delegate: DeviceRow {
                        required property var modelData
                        required property int index
                        c: win.look
                        device: modelData
                        where: store.state(modelData.id)
                        owner: (store.live[modelData.id] || {}).owner || ""
                        selected: win.at === index
                        active: nav.activeFocus
                        onClicked: { win.at = index; keys.toList() }
                    }
                }
                Item { Layout.fillHeight: true }
            }

            Item {
                id: page
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                AppPageHeader {
                    id: header
                    width: win.stacked ? parent.width : picker.x
                    c: win.look
                    title: win.device ? win.device.name : ""
                    subtitle: win.line
                    AppHeaderButton { c: win.look; visible: !keys.navShown; glyph: "panel-left"; tip: "Devices"; keys: "Tab"; tipAlign: "right"; onClicked: keys.toSidebar() }
                    AppButton { c: win.look; large: true; strong: true; visible: store.loaded && win.where === "off"; glyph: "power"; label: "Turn on"; onClicked: store.enable() }
                }
                Loader {
                    id: drawing
                    active: win.device !== null
                    readonly property real side: header.indent
                    x: side
                    y: header.height + (win.stacked ? 10 : 20)
                    width: header.width - 2 * side
                    // Under it in a narrow window the actions take the rest
                    height: win.stacked && win.device ? Math.min(win.height * 0.45, width * win.device.h / win.device.w) : parent.height - y - 24
                    sourceComponent: DeviceView {
                        c: win.look
                        store: win.ctl
                        device: win.device
                        picked: win.control ? win.control.id : ""
                        hasKeys: view.activeFocus
                        onClicked: id => { win.pick(id); view.forceActiveFocus() }
                    }
                }
                // What has the keys on the page: it stays while the drawing is made anew for another device
                Item { id: view; focus: true; anchors.fill: drawing }
                Picker {
                    id: picker
                    visible: win.device !== null
                    under: win.stacked
                    x: under ? 0 : parent.width - width
                    y: under ? drawing.y + drawing.height + 18 : 0
                    width: under ? parent.width : win.tight ? 290 : 330
                    height: parent.height - y
                    c: win.look
                    store: store
                    device: win.device || ({ id: "" })
                    control: win.control
                    onChosen: action => { win.give(action); view.forceActiveFocus() }
                    onGone: view.forceActiveFocus()
                }
            }
        }
        function start() { keys.navOpen = false; if (control && !control.springs) picker.start() }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppReload {}
}

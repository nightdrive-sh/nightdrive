import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Home, Nightdrive's window of Home Assistant's rooms and lights, only those the user chose (#5064): the rooms in the
// sidebar, the picked one's lights beside it, live from Home Assistant (Store.qml, bin/nighthome). This file holds the
// window together: which room and light are picked, where the keys are, the narrow window's turns, the panels that ask,
// and the keys themselves (their sheet: KeyHelp.qml).
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Home"
        implicitWidth: 860
        implicitHeight: 600
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }
        Store { id: store; onAdded: id => win.pickRoom(id) }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c
        Component.onCompleted: store.load()

        property string roomId: ""
        readonly property int roomIndex: Math.max(0, store.rooms.findIndex(r => r.id === roomId))
        readonly property var room: store.rooms.length ? store.rooms[roomIndex] : null
        property int lightIndex: 0
        readonly property var lights: room ? room.lights : []
        readonly property var light: lights.length ? lights[Math.min(lightIndex, lights.length - 1)] : null
        property bool inLights: false        // the keys are in the room's lights, not the sidebar
        onLightsChanged: { if (lightIndex >= lights.length) lightIndex = Math.max(0, lights.length - 1); if (!lights.length) inLights = false }

        function pickRoom(id) { roomId = id; lightIndex = 0 }
        function stepRoom(d) { const n = store.rooms.length; if (n) pickRoom(store.rooms[(roomIndex + d + n) % n].id) }
        function roomAt(i) { if (store.rooms.length) pickRoom(store.rooms[Math.max(0, Math.min(store.rooms.length - 1, i))].id) }
        function stepLight(d) { if (lights.length) lightIndex = Math.max(0, Math.min(lights.length - 1, lightIndex + d)) }
        function toLights() { if (lights.length) inLights = true }

        // Narrow windows: below onePaneMax the rooms and a room's lights take turns, as in Garage: the sidebar shows while
        // the keys are in it. ⌘B shows and hides the sidebar in a wide window
        readonly property int onePaneMax: 600
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null
        readonly property bool sidebarShown: onePane ? !inLights : sidebarChoice !== null ? sidebarChoice : true

        // Brightness by key: ← → a step of 10 %, from off → starts at 10 %; ⇧ the ends
        function dim(d, toEnd) {
            const l = light ? store.stateOf(light.id) : null
            if (!l || l.state === "unavailable") return
            if (!l.dimmable) { store.switchLights([light.id], d > 0); return }
            const now = l.on ? Math.round(l.bright * 100) : 0
            store.setBright([light.id], toEnd ? (d > 0 ? 100 : 1) : Math.max(d < 0 && now > 10 ? 1 : 0, Math.min(100, now + 10 * d)))
        }

        // ⌘Z: the last change that can be taken back (a light taken out of a room)
        property var undo: null
        function undoLast() { const u = undo; undo = null; toast.hide(); if (u) u() }

        function removeLight() {
            if (!light || !room) return
            const r = room, id = light.id, at = lightIndex, name = store.nameOf(r, light)
            store.removeLight(r.id, id)
            undo = () => store.addLight(r.id, id, at)
            toast.show(name + " is out of " + r.name, { action: "Undo", run: () => win.undoLast() })
        }
        function renameLight() {
            if (!light || !room) return
            const r = room, id = light.id, shown = store.nameOf(r, light), own = !!light.name
            // ⏎ on the name as it was changes nothing: Home Assistant's, shown shortened, isn't made the light's own
            namePanel.ask("Rename the light", shown, name => { if (own || name.trim() !== shown) store.renameLight(r.id, id, name) }, -1,
                          "Empty: Home Assistant's name. It changes only in Home.")
        }
        function moveLight(d) {
            if (!light || !room) return
            const to = lightIndex + d
            if (to < 0 || to >= lights.length) return
            store.moveLight(room.id, light.id, to)
            lightIndex = to
        }
        function newRoom() { namePanel.ask("New room", "", name => store.addRoom(name)) }
        function renameRoom() { if (room) { const r = room; namePanel.ask("Rename the room", r.name, name => store.renameRoom(r.id, name)) } }
        function removeRoom() {
            if (!room) return
            confirmPanel.room = room
            confirmPanel.question = "Remove " + room.name + " from Home?"
            confirmPanel.detail = "Its lights stay in Home Assistant, as they are."
        }

        // Add light: every light Home Assistant has that isn't in the room yet, the room's own area's first, then by name
        function addLight() {
            if (!room) return
            const r = room
            store.loadAll(() => {
                const have = {}
                for (const l of r.lights) have[l.id] = true
                const rows = store.all.filter(l => !have[l.id])
                    .sort((a, b) => (a.area === r.name ? 0 : 1) - (b.area === r.name ? 0 : 1) || a.name.localeCompare(b.name))
                    .map(l => ({ text: l.name, detail: l.area || "", glyph: l.on ? "lightbulb" : "lightbulb-off", id: l.id,
                                 tint: l.on ? Theme.caution : "" }))
                addMenu.room = r.id
                addMenu.title = "Add a light to " + r.name
                addMenu.open(page.addAnchor, rows)
            })
        }

        // The window's keys are off while a panel or the menu asks: a Shortcut fires before the focused field's keys, so
        // ⌘⌫ clearing a name would take the light out of its room
        readonly property bool asking: namePanel.visible || confirmPanel.visible || addMenu.shown
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+Shift+N", "Meta+Shift+N"]; onActivated: win.newRoom() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+N", "Meta+N"]; onActivated: win.addLight() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+B", "Meta+B"]; onActivated: if (win.onePane) win.inLights = !win.inLights; else win.sidebarChoice = !win.sidebarShown }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+Z", "Meta+Z"]; onActivated: win.undoLast() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+Up", "Meta+Up"]; onActivated: if (win.inLights) win.moveLight(-1) }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+Down", "Meta+Down"]; onActivated: if (win.inLights) win.moveLight(1) }
        // In a field ⌘⌫ deletes to the line's start, as TextKeys would (Garage's way): ⌘⌫ comes as Meta+Backspace and a
        // TextInput doesn't take it (#4806)
        Shortcut {
            sequences: ["Ctrl+Backspace", "Meta+Backspace"]; autoRepeat: false
            onActivated: {
                const f = keys.Window.activeFocusItem
                if (f && typeof f.cursorPosition === "number" && f.readOnly === false) TextKeys.removeLine(f, -1)
                else if (!win.asking) { if (win.inLights) win.removeLight(); else win.removeRoom() }
            }
        }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

        // `nighthome` brings the window forward through the kit (app.sh waits for this target to answer)
        IpcHandler {
            target: "nighthome"
            function room(id: string): void { win.pickRoom(id) }
            function addLight(): void { win.addLight() }
        }

        // g starts a pair, as in every Nightdrive app: gg the first (⇧G the last)
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            RoomSidebar {
                id: sidebar
                visible: win.sidebarShown
                Layout.preferredWidth: win.onePane ? -1 : 210
                Layout.fillWidth: win.onePane
                c: win.look
                store: store
                current: win.room ? win.room.id : ""
                active: keys.activeFocus && !win.inLights
                onPicked: id => { win.pickRoom(id); if (win.onePane) win.toLights(); keys.forceActiveFocus() }
                onNewRoom: win.newRoom()
            }
            RoomPage {
                id: page
                readonly property Item addAnchor: page
                visible: !win.onePane || win.inLights || !win.sidebarShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                room: win.room
                index: win.lightIndex
                active: keys.activeFocus && win.inLights
                onAddLight: win.addLight()
                onPicked: i => { win.lightIndex = i; win.inLights = true; keys.forceActiveFocus() }
            }
        }

        // The keys, in one place: the sidebar's while inLights is false, the lights' while true (KeyHelp.qml lists them)
        Item {
            id: keys
            focus: true
            Keys.onPressed: e => {
                const k = e.key, t = e.text
                win.look.moved(e)
                if (sheet.shown || k === Qt.Key_Question) { sheet.pressed(e); if (e.accepted || k === Qt.Key_Question) return }
                if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) return
                const shift = e.modifiers & Qt.ShiftModifier
                if (win.gPending) {
                    win.gPending = false; gTimer.stop()
                    if (t === "g") { if (win.inLights) win.lightIndex = 0; else win.roomAt(0); e.accepted = true; return }
                }
                const step = d => win.inLights ? win.stepLight(d) : win.stepRoom(d)
                if (k === Qt.Key_Down || t === "j") step(1)
                else if (k === Qt.Key_Up || t === "k") step(-1)
                else if (k === Qt.Key_Home) win.inLights ? win.lightIndex = 0 : win.roomAt(0)
                else if (k === Qt.Key_End || t === "G") win.inLights ? win.lightIndex = win.lights.length - 1 : win.roomAt(store.rooms.length - 1)
                else if (t === "g") { win.gPending = true; gTimer.restart() }
                else if (t.length === 1 && t >= "1" && t <= "9") win.roomAt(Number(t) - 1)
                else if (t === "a") { if (win.room) store.switchRoom(win.room) }
                else if (t === "n") win.addLight()
                else if (!win.inLights) {
                    if (k === Qt.Key_Right || t === "l" || t === "o" || k === Qt.Key_Return || k === Qt.Key_Enter) win.toLights()
                    else if (t === "r" || k === Qt.Key_F2) win.renameRoom()
                    else if (t === "d" || k === Qt.Key_Delete) win.removeRoom()
                    else return
                } else {
                    if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) { if (win.light) store.toggle(win.light.id) }
                    else if (k === Qt.Key_Left) win.dim(-1, shift)
                    else if (k === Qt.Key_Right) win.dim(1, shift)
                    else if (t === "h" || k === Qt.Key_Escape) win.inLights = false
                    else if (t === "r" || k === Qt.Key_F2) win.renameLight()
                    else if (t === "d" || k === Qt.Key_Delete) win.removeLight()
                    else return
                }
                e.accepted = true
            }
        }

        AppEmpty {
            anchors.centerIn: parent
            c: win.look
            visible: store.loaded && !store.rooms.length || !store.loaded && store.loadError !== ""
            danger: !store.loaded
            title: danger ? "" : "No rooms yet."
            text: danger ? store.loadError + "\n\nTrying again…" : "Press ⌘⇧N to make one, then n to add its lights."
        }

        // Home Assistant not reached, or a call that failed: at the foot until ✕ (or reached again)
        AppNote {
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 20
            anchors.leftMargin: (win.sidebarShown && !win.onePane ? sidebar.width : 0) + 20
            c: win.look
            text: store.error || (store.loaded && store.offline ? store.offline + " · trying again" : "")
            tone: store.error ? win.look.danger : Theme.caution
            onDismissed: store.error = ""
        }

        AppMenu {
            id: addMenu
            property string room: ""
            c: win.look
            offsetX: Math.max(24, page.width - 360)
            onPicked: item => { store.addLight(room, item.id); keys.forceActiveFocus() }
            onClosed: keys.forceActiveFocus()
        }

        AppPrompt {
            id: namePanel
            behind: content
            c: win.look
            okLabel: "Save"
            onClosed: keys.forceActiveFocus()
        }

        AppConfirm {
            id: confirmPanel
            property var room: null
            behind: content
            visible: room !== null
            c: win.look
            action: "Remove"
            onAnswered: ok => { const r = room; room = null; if (ok && r) store.removeRoom(r.id); keys.forceActiveFocus() }
        }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }

        // The first start: the rooms were made from Home Assistant's areas, said once
        Connections {
            target: store
            function onFreshChanged() {
                if (store.fresh) toast.show("Your rooms come from Home Assistant's areas: n adds a light, d takes one out", { duration: 8000 })
            }
            function onRoomsChanged() { if (!win.roomId && store.rooms.length) win.roomId = store.rooms[0].id }
        }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

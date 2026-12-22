import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Page.js" as Page

// Home, Nightdrive's window of Home Assistant's rooms, only what the user chose (#5064): the rooms in the sidebar (the
// window calls them groups, as not all are rooms, #5126; the code, the commands and home.json say room), the picked one's
// page of blocks beside it (#5068), live from Home Assistant (Store.qml, bin/nighthome). This file holds the window together: which room is picked, whether the keys are in the sidebar or on the page, the narrow window's turns,
// the panels that ask, and the keys themselves (their sheet: KeyHelp.qml). Changing a page is PageEdits.qml's, and
// with a drag BlockDrag.qml's.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Home"
        implicitWidth: 860
        implicitHeight: 600
        color: c.bg
        onClosed: unsent.quit()

        AppLook { id: c; compact: win.width < 900 }
        Store { id: store }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c
        Component.onCompleted: store.load()

        property string roomId: ""
        readonly property int roomIndex: Math.max(0, store.rooms.findIndex(r => r.id === roomId))
        readonly property var room: store.rooms.length ? store.rooms[roomIndex] : null
        property bool inPage: false          // the keys are on the page, not in the sidebar

        function pickRoom(id) { roomId = id }
        function stepRoom(d) { roomAt(roomIndex + d) }
        function roomAt(i) { if (store.rooms.length) pickRoom(store.rooms[Math.max(0, Math.min(store.rooms.length - 1, i))].id) }
        function toPage() { if (page.places.length) inPage = true }

        // Narrow windows: below onePaneMax the rooms and a page take turns, as in Garage: the sidebar shows while the
        // keys are in it. ⌘B shows and hides the sidebar in a wide window
        readonly property int onePaneMax: 600
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null
        // Claude beside the page (HomeClaude.qml): with it the rooms make way up to claudeRoom, and in one pane so does
        // the page
        property bool claudeShown: false
        readonly property int claudeRoom: 860
        readonly property bool crowded: claudeShown && width <= claudeRoom
        readonly property bool sidebarShown: crowded ? false : onePane ? !inPage : sidebarChoice !== null ? sidebarChoice : true
        // One pane, Claude's: the page and the rooms are out of sight, so no key may reach them (a would switch lights)
        readonly property bool covered: claudeShown && onePane
        function showClaude(on) {
            claudeShown = on
            if (on) Qt.callLater(claude.focusForward)
            else keys.forceActiveFocus()
        }
        // ⌘B where the rooms made way for Claude: they come back in its place
        function turnSidebar() {
            if (crowded) { showClaude(false); if (onePane) inPage = false; else sidebarChoice = true }
            else if (onePane) inPage = !inPage
            else sidebarChoice = !sidebarShown
        }

        function newRoom() { namePanel.ask("New group", "", name => store.edit(["room", "add", name], id => win.pickRoom(id))) }
        function removeRoom() {
            if (!room) return
            confirmPanel.room = room
            confirmPanel.question = "Remove " + room.name + " from Home?"
            confirmPanel.detail = "What is on its page stays in Home Assistant, as it is."
        }

        // The window's keys are off while a panel or a menu asks: a Shortcut fires before the focused field's keys, so
        // ⌘⌫ clearing a name would take the light out of its room
        readonly property bool busy: namePanel.visible || confirmPanel.visible || iconPanel.visible || roomLook.visible || colourPanel.visible || edits.asking
        // So they are while a block is dragged: ⌘⌫ would take another one off the page meanwhile
        readonly property bool asking: busy || askPanel.visible || blockDrag.active
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+Shift+N", "Meta+Shift+N"]; onActivated: win.newRoom() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+N", "Meta+N"]; onActivated: edits.add() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.turnSidebar() }
        Shortcut { enabled: !win.asking; sequences: ["Ctrl+J", "Meta+J"]; onActivated: claude.turn(win.claudeShown, on => win.showClaude(on)) }
        // While something is written to Claude ⌘Z is the field's own; from the empty one, where the keys are after asking for
        // a change, it takes that back (undoAsked)
        readonly property bool writing: claude.activeFocus && claude.draft !== ""
        Shortcut { enabled: !win.asking && !win.writing; sequences: ["Ctrl+Z", "Meta+Z"]; onActivated: edits.turn(true) }
        Shortcut { enabled: !win.asking && !win.writing; sequences: ["Ctrl+Shift+Z", "Meta+Shift+Z"]; onActivated: edits.turn(false) }
        // ⌥, as Tasks moves its tasks: ⌘ + an arrow is the desktop's (the window that way), and moves nothing here (#5136)
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Alt+Up"; onActivated: edits.move(-1) }
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Alt+Down"; onActivated: edits.move(1) }
        // Ctrl ↑ ↓: the group before or after, from its page too, as every app's sidebar (#5667)
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Ctrl+Up"; onActivated: win.stepRoom(-1) }
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Ctrl+Down"; onActivated: win.stepRoom(1) }
        // Along its row or line, and to the column beside (#5129)
        readonly property bool moving: inPage && !asking && !claude.activeFocus && !covered
        Shortcut { enabled: win.moving; sequences: ["Alt+Left", "Ctrl+Left"]; onActivated: edits.moveAlong(-1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Right", "Ctrl+Right"]; onActivated: edits.moveAlong(1) }
        // With ⇧ the whole section of what is picked
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Up", "Ctrl+Shift+Up"]; onActivated: edits.moveSection(0, -1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Down", "Ctrl+Shift+Down"]; onActivated: edits.moveSection(0, 1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Left", "Ctrl+Shift+Left"]; onActivated: edits.moveSection(-1, 0) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Right", "Ctrl+Shift+Right"]; onActivated: edits.moveSection(1, 0) }
        // ⌘⌫ takes the picked block off the page. In a field it is off: ⌘⌫ (to the line's start) and ⌥⌫, which comes as
        // Ctrl+Backspace (keyd) and deletes a word, are the field's own there (the kit's TextKeys, #5091)
        Shortcut {
            enabled: !TextKeys.typing(keys.Window.activeFocusItem)
            sequences: ["Ctrl+Backspace", "Meta+Backspace"]; autoRepeat: false
            onActivated: if (!win.asking && !claude.activeFocus && !win.covered) edits.remove()
        }
        Shortcut { sequence: "Ctrl+Q"; onActivated: unsent.quit() }

        // `nighthome` brings the window forward through the kit (app.sh waits for this target to answer)
        IpcHandler {
            target: "nighthome"
            function room(id: string): void { win.pickRoom(id) }
            function add(): void { edits.add() }
            function page(key: string): void { win.inPage = true; page.goTo(key) }
            // Claude shown or hidden, and a line to it as its field sends it (tests)
            function claude(shown: bool): void { win.showClaude(shown) }
            function ask(text: string): void { win.showClaude(true); claude.send(text) }
            // A right click's menu on the block with this key, at x y in the window (tests: testwin has no pointer)
            function menuAt(key: string, x: int, y: int): void { win.inPage = true; page.goTo(key); edits.openMenu(page.face, Qt.point(x, y)) }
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
                active: keys.activeFocus && !win.inPage
                onPicked: id => { win.pickRoom(id); win.inPage = win.onePane; keys.forceActiveFocus() }
                onNewRoom: win.newRoom()
                claudeButton: win.onePane && claude.can && !win.claudeShown
                onClaudeAsked: win.showClaude(true)
                onMoved: (id, to, group) => edits.moveRoom(id, to, group)
                onMenuAsked: id => { win.pickRoom(id); win.inPage = false; keys.forceActiveFocus(); edits.openMenu(sidebar.pickedRow) }
            }
            RoomPage {
                id: page
                visible: !win.onePane || !win.claudeShown && (win.inPage || !win.sidebarShown)
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                room: win.room
                active: keys.activeFocus && win.inPage
                claudeButton: claude.can && !win.claudeShown
                claudeAsks: claude.ask !== null
                onClaudeAsked: win.showClaude(true)
                onPlacesChanged: if (!places.length && !win.onePane) win.inPage = false
                onAddAsked: edits.add()
                onMenuAsked: at => edits.openMenu(page.face, at)
                onButtonMenuAsked: edits.openMenu(null)
                onColourAsked: id => edits.showColours(id)
                onPicked: key => { win.inPage = true; page.goTo(key); keys.forceActiveFocus() }
                onCarried: (key, phase, at) => blockDrag.took(key, phase, at)
            }
            // A card with room around it, as Forge's
            HomeClaude {
                id: claude
                visible: win.claudeShown
                Layout.fillWidth: win.onePane
                Layout.preferredWidth: win.onePane ? -1 : Math.round(Math.min(460, (win.width - (win.sidebarShown ? sidebar.width : 0)) * 0.48))
                Layout.fillHeight: true
                Layout.topMargin: 14; Layout.bottomMargin: 14; Layout.rightMargin: 14; Layout.leftMargin: win.onePane ? 14 : 0
                c: win.look
                store: store
                room: win.room
                toast: toast
                onHide: win.showClaude(false)
                onLeave: keys.forceActiveFocus()
                onOpenRoom: id => win.pickRoom(id)
                undoes: true
                // Asked while it is hidden: said once, and the page's button says it until it is answered
                onAskChanged: if (ask && !win.claudeShown) toast.show("Claude asks you something", { action: "Answer", run: () => win.showClaude(true), duration: 8000 })
                onUndoAsked: back => { if (!win.asking) edits.turn(back) }
            }
        }

        // The keys, in one place: the sidebar's while inPage is false, the page's while true (KeyHelp.qml lists them)
        Item {
            id: keys
            focus: true
            Keys.onPressed: e => {
                const k = e.key, t = e.text
                // While a block is dragged the keys wait; Esc lets it go
                if (blockDrag.active) { if (e.key === Qt.Key_Escape) blockDrag.cancel(); e.accepted = true; return }
                if (win.asking) return
                win.look.moved(e)
                if (sheet.shown || k === Qt.Key_Question) { sheet.pressed(e); if (e.accepted || k === Qt.Key_Question) return }
                if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) return
                if (win.covered) {
                    if (k === Qt.Key_Escape) win.showClaude(false)
                    else if (k === Qt.Key_Return || k === Qt.Key_Enter) claude.focusForward()
                    else return
                    e.accepted = true
                    return
                }
                if (win.gPending) {
                    win.gPending = false; gTimer.stop()
                    if (t === "g") { if (win.inPage) page.ends(false); else win.roomAt(0); e.accepted = true; return }
                }
                if (k === Qt.Key_Home) win.inPage ? page.ends(false) : win.roomAt(0)
                else if (k === Qt.Key_End || t === "G") win.inPage ? page.ends(true) : win.roomAt(store.rooms.length - 1)
                else if (t === "g") { win.gPending = true; gTimer.restart() }
                else if (t.length === 1 && t >= "1" && t <= "9") win.roomAt(Number(t) - 1)
                else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { if (win.inPage) win.inPage = false; else win.toPage() }
                else if (t === "a") { if (win.room) store.switchRoom(win.room) }
                else if (t === "n") edits.add()
                else if (t === "m") edits.openMenu(win.inPage ? page.face : sidebar.visible ? sidebar.pickedRow : null)
                else if (t === "r" || k === Qt.Key_F2) edits.rename()
                else if (t === "d" || k === Qt.Key_Delete) edits.remove()
                else if (!(win.inPage ? onPage(e) : inSidebar(e))) return
                e.accepted = true
            }
            function inSidebar(e) {
                const k = e.key, t = e.text
                if (k === Qt.Key_Down || t === "j") win.stepRoom(1)
                else if (k === Qt.Key_Up || t === "k") win.stepRoom(-1)
                else if (k === Qt.Key_Right || t === "l" || t === "o" || k === Qt.Key_Return || k === Qt.Key_Enter) win.toPage()
                else return false
                return true
            }
            // Among cards the arrows and h j k l go in two directions, so a light is dimmed there with − and +; in rows
            // ← → do that, or go to the column beside from what has nothing to set. h and l go to it from anything (#5129).
            // ⇧← ⇧→ go to a value's ends in both
            function onPage(e) {
                const k = e.key, t = e.text, cards = page.inCards
                const d = k === Qt.Key_Left ? -1 : k === Qt.Key_Right ? 1 : 0
                if (k === Qt.Key_Down || t === "j") page.move(0, 1)
                else if (k === Qt.Key_Up || t === "k") page.move(0, -1)
                else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) { if (!e.isAutoRepeat) page.activate() }
                else if (k === Qt.Key_Escape) win.inPage = false
                else if (d && (e.modifiers & Qt.ShiftModifier)) page.step(d, true)
                else if (t === "h" || (cards && d < 0)) { if (!page.move(-1, 0)) win.inPage = false }
                else if (cards && (t === "l" || d > 0)) page.move(1, 0)
                else if (d) { if (page.steps) page.step(d, false); else page.move(d, 0) }
                else if (t === "-" || t === "+" || t === "=") page.step(t === "-" ? -1 : 1, false)
                else if (t === "o" || t === "l") { if (t === "o" || !page.move(1, 0)) page.unfold() }
                else if (t === "t") edits.tint()
                else if (t === "w") edits.widen(page.face)
                else return false
                return true
            }
        }

        AppEmpty {
            // In the middle of what Claude leaves
            anchors.centerIn: parent
            anchors.horizontalCenterOffset: win.claudeShown ? -(claude.width + 14) / 2 : 0
            room: parent.width - (win.claudeShown ? claude.width + 14 : 0) - 40
            c: win.look
            visible: !(win.onePane && win.claudeShown) && (store.loaded && !store.rooms.length || !store.loaded && store.loadError !== "")
            danger: !store.loaded
            title: danger ? "" : "No groups yet."
            text: danger ? store.loadError + "\n\nTrying again…" : "Press ⌘⇧N to make one, then n to add what is in it."
        }

        // Home Assistant not reached, or a call that failed: at the foot until ✕ (or reached again)
        AppNote {
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            anchors.margins: 20
            anchors.rightMargin: (win.claudeShown && !win.onePane ? claude.width + 14 : 0) + 20
            anchors.leftMargin: (win.sidebarShown && !win.onePane ? sidebar.width : 0) + 20
            c: win.look
            text: store.error || (store.loaded && store.offline ? store.offline + " · trying again" : "")
            tone: store.error ? win.look.danger : Theme.caution
            onDismissed: store.error = ""
        }

        PageEdits {
            id: edits
            roomSlide: sidebar.slide
            anchors.fill: parent
            c: win.look
            store: store
            page: page
            prompt: namePanel
            icons: iconPanel
            roomLook: roomLook
            colours: colourPanel
            toast: toast
            inPage: win.inPage
            held: askPanel.visible
            onRemoveRoomAsked: win.removeRoom()
            onRoomAsked: id => win.pickRoom(id)
            onShown: key => { win.inPage = true; page.goTo(key) }
            onClosed: keys.forceActiveFocus()
        }

        BlockDrag {
            id: blockDrag
            anchors.fill: parent
            c: win.look
            store: store
            page: page
            sidebar: sidebar
            edits: edits
            onStarted: keys.forceActiveFocus()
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
            onAnswered: ok => { const r = room; room = null; if (ok && r) store.edit(["room", "remove", r.id]); keys.forceActiveFocus() }
        }

        IconPanel { id: iconPanel; behind: content; c: win.look; onClosed: keys.forceActiveFocus() }
        RoomLook { id: roomLook; behind: content; c: win.look; store: store; onClosed: keys.forceActiveFocus() }
        ColourPanel { id: colourPanel; behind: content; c: win.look; store: store; onClosed: keys.forceActiveFocus() }
        AskPanel { id: askPanel; held: win.busy || sheet.shown; behind: content; c: win.look; things: store.things; onDone: keys.forceActiveFocus() }
        Connections { target: store.things; function onAsked(ask, job) { askPanel.add(ask, job) } }

        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }

        Binding { target: store.things; property: "graphs"; value: win.room ? Page.graphs(store.types, win.room) : [] }
        Binding { target: store.things.daily; property: "ids"; value: win.room ? Page.daily(store.types, win.room) : [] }

        // The first start: the rooms were made from Home Assistant's areas, said once
        Connections {
            target: store
            function onFreshChanged() {
                if (store.fresh) toast.show("Your groups come from Home Assistant's areas: n adds to one, d takes out", { duration: 8000 })
            }
            // The first room also when the one shown is gone: by its id, as ⌥↓ would else move it and go on to the next first
            function onRoomsChanged() { if (store.rooms.length && !store.rooms.some(r => r.id === win.roomId)) win.roomId = store.rooms[0].id }
        }
    }

    // What is written to Claude and not sent, on disk until it is (#5048)
    AppDraft {
        id: unsent
        name: "home"
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        onFailed: why => toast.show(why, { danger: true })
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

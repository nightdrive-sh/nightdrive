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
// the panels that ask, and what the keys do (kit/AppKeys; their sheet: KeyHelp.qml). Changing a page is PageEdits.qml's, and
// with a drag BlockDrag.qml's.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Home"
        implicitWidth: 860
        implicitHeight: 600
        color: c.bg
        onClosed: quit()
        // The user's own close: the next start has the group alone
        function quit() { homeKeep.close(); unsent.quit() }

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
        function roomAt(i) { if (store.rooms.length) pickRoom(store.rooms[Math.max(0, Math.min(store.rooms.length - 1, i))].id) }
        // ⌘K's pick (RoomJump): the page's keys, as one goes there to do something; Claude over the page makes way
        function goPlace(p) {
            // Taken away while the menu was open (Claude, another computer): the keys mustn't land on another group's lights
            if (!store.rooms.some(r => r.id === p.room)) { toast.show(p.text + " isn't in Home any more"); return }
            if (covered) claudeShown = false
            pickRoom(p.room)
            if (p.key && !page.show(p.key)) { toast.show(p.text + " isn't on the page any more"); inPage = false; keys.forceActiveFocus(); return }
            inPage = onePane || page.places.length > 0
            keys.forceActiveFocus()
        }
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
        readonly property bool busy: namePanel.visible || confirmPanel.visible || iconPanel.visible || roomLook.visible || colourPanel.visible || edits.asking || jump.shown
        // So they are while a block is dragged: ⌘⌫ would take another one off the page meanwhile
        readonly property bool asking: busy || askPanel.visible || blockDrag.active
        // While something is written to Claude ⌘Z is the field's own; from the empty one, where the keys are after asking for
        // a change, it takes that back (undoAsked)
        readonly property bool writing: claude.activeFocus && claude.draft !== ""
        Shortcut { enabled: !win.asking && !win.writing; sequences: ["Ctrl+Shift+Z", "Meta+Shift+Z"]; onActivated: edits.turn(false) }
        // ⌥, as Tasks moves its tasks: ⌘ + an arrow is the desktop's (the window that way), and moves nothing here (#5136)
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Alt+Up"; onActivated: edits.move(-1) }
        Shortcut { enabled: !win.asking && !claude.activeFocus && !win.covered; sequence: "Alt+Down"; onActivated: edits.move(1) }
        // Along its row or line, and to the column beside (#5129)
        readonly property bool moving: inPage && !asking && !claude.activeFocus && !covered
        Shortcut { enabled: win.moving; sequences: ["Alt+Left", "Ctrl+Left"]; onActivated: edits.moveAlong(-1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Right", "Ctrl+Right"]; onActivated: edits.moveAlong(1) }
        // With ⇧ the whole section of what is picked
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Up", "Ctrl+Shift+Up"]; onActivated: edits.moveSection(0, -1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Down", "Ctrl+Shift+Down"]; onActivated: edits.moveSection(0, 1) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Left", "Ctrl+Shift+Left"]; onActivated: edits.moveSection(-1, 0) }
        Shortcut { enabled: win.moving; sequences: ["Alt+Shift+Right", "Ctrl+Shift+Right"]; onActivated: edits.moveSection(1, 0) }

        // `nighthome` brings the window forward through the kit (app.sh waits for this target to answer)
        IpcHandler {
            target: "nighthome"
            function room(id: string): void { homeKeep.drop(); win.pickRoom(id) }
            function add(): void { edits.add() }
            function jump(): void { jump.show() }      // ⌘K's menu, for pictures
            function page(key: string): void { homeKeep.drop(); win.inPage = true; page.goTo(key) }
            // Claude shown or hidden, and a line to it as its field sends it (tests)
            function claude(shown: bool): void { win.showClaude(shown) }
            function ask(text: string): void { win.showClaude(true); claude.send(text) }
            // A right click's menu on the block with this key, at x y in the window (tests: testwin has no pointer)
            function menuAt(key: string, x: int, y: int): void { win.inPage = true; page.goTo(key); edits.openMenu(page.face, Qt.point(x, y)) }
        }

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

        // Where the keys are, the sidebar's and the page's alike (inPage): the shared ones are the kit's (AppKeys), which stands
        // here and not in content, so Claude's field and its cards keep theirs. Off while a panel, a menu or a drag asks
        Item {
            id: keys
            focus: true
            Keys.enabled: !win.asking
            AppKeys {
                id: shared
                enabled: !win.asking
                app: "home"
                c: win.look
                sheet: sheet; list: keys; goTo: jump
                inSidebar: !win.inPage
                marks: false
                inFields: win.writing ? [] : ["undo"]
                // ⌘ + an arrow is the desktop's (#5136): only Ctrl ↑ ↓ step the groups
                takes: (t, e) => (!win.covered || t === "Esc" || t === "⏎") && !(e.modifiers & Qt.MetaModifier && /[↑↓←→]$/.test(t))
                navCount: store.rooms.length; navIndex: win.roomIndex
                onNavPicked: i => win.roomAt(i)
                readonly property var both: ({
                    views: i => win.roomAt(i),          // past the last one, the last
                    "new": () => edits.add(),
                    newFolder: () => win.newRoom(),
                    rename: () => edits.rename(),
                    // ⌘⌫ comes from Claude's cards too, where it takes nothing off the page
                    "delete": () => { if (!claude.activeFocus && !win.covered) edits.remove() },
                    undo: () => { if (!win.writing) edits.turn(true) },
                    claude: () => claude.turn(win.claudeShown, on => win.showClaude(on)),
                    sidebar: () => win.turnSidebar(),
                    quit: () => win.quit()
                })
                does: Object.assign({
                    move: d => page.move(0, d),
                    ends: last => page.ends(last),
                    open: () => page.unfold(),
                    back: () => { if (!page.move(-1, 0)) win.inPage = false },
                    panes: () => win.inPage = false,
                    close: () => { if (win.covered) win.showClaude(false); else win.inPage = false }
                }, both)
                navDoes: Object.assign({
                    open: () => { if (win.covered) claude.focusForward(); else win.toPage() },
                    back: () => {},
                    panes: () => win.toPage(),
                    close: () => { if (win.covered) win.showClaude(false) }
                }, both)
                readonly property var ownBoth: ({
                    a: () => { if (win.room) store.switchRoom(win.room) },
                    m: () => edits.openMenu(win.inPage ? page.face : sidebar.visible ? sidebar.pickedRow : null)
                })
                // Among cards the arrows and h j k l go in two directions, so a light is dimmed there with − and +; in rows
                // ← → do that, or go to the column beside from what has nothing to set. h and l go to it from anything (#5129).
                // ⇧← ⇧→ go to a value's ends in both
                own: Object.assign({
                    "⏎": () => { if (win.covered) claude.focusForward(); else page.activate() },
                    Space: e => { if (!e.isAutoRepeat) page.activate() },       // held, it would turn on and off by turns
                    "←": () => { if (page.inCards) return pass; if (page.steps) page.step(-1, false); else page.move(-1, 0) },
                    "→": () => { if (!page.inCards && page.steps) page.step(1, false); else page.move(1, 0) },
                    l: () => { const cards = page.inCards; if (!page.move(1, 0) && !cards) page.unfold() },
                    "⇧←": () => page.step(-1, true), "⇧→": () => page.step(1, true),
                    "-": () => page.step(-1, false), "+": () => page.step(1, false), "=": () => page.step(1, false),
                    t: () => edits.tint(),
                    w: () => edits.widen(page.face)
                }, ownBoth)
                navOwn: ownBoth
                ownRepeats: ["h", "l", "-", "+", "="]
            }
        }
        // Esc lets a dragged block go; the other keys wait meanwhile
        Shortcut { enabled: blockDrag.active; sequence: "Escape"; onActivated: blockDrag.cancel() }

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

        RoomJump { id: jump; c: win.look; store: store; onPicked: place => win.goPlace(place) }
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

    // Where it is, over a restart, an update and a crash (#5906)
    HomeKeep { id: homeKeep; win: win; store: store; page: page }
    // What is written to Claude and not sent, on disk until it is (#5048)
    AppDraft {
        id: unsent
        name: "home"
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        leave: () => { homeKeep.leave(); unsent.quit() }
        onFailed: why => toast.show(why, { danger: true })
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

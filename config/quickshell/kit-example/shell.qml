import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// The smallest app on the kit (#5668), to start a new one from and to press the shared keys in: boxes in the sidebar, the
// things in the picked one beside it, all made up and kept in memory. No key code: AppKeys has the shared keys, and what
// can be done to a thing is in its `does`. See it: nightdrive testwin -- qs -p config/quickshell/kit-example
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}
        title: "Example"
        implicitWidth: 1000
        implicitHeight: 640
        color: c.bg
        onClosed: { place.close(); Qt.quit() }      // the user's own close: nothing open at the next start

        AppLook { id: c; compact: win.width < 900 }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        readonly property var boxes: ["Red", "Green", "Blue"]
        property int box: 0
        property int index: 0
        property int lastId: 12
        property var things: Array.from({ length: 12 }, (_, i) => ({ id: i + 1, box: i % 3, name: "Thing " + (i + 1) }))
        readonly property var shown: things.filter(t => t.box === box && t.name.toLowerCase().includes(search.text.toLowerCase()))
        onShownChanged: index = Math.max(0, Math.min(shown.length - 1, index))
        property var clip: ({ ids: [], cut: false })

        // Every change goes through here, so ⌘Z takes it back
        function change(next, said) {
            const was = things
            things = next
            keys.clearMarks()
            toast.show(said, { action: "Undo", run: () => things = was })
        }
        function some(rows) { return rows.length === 1 ? rows[0].name : rows.length + " things" }
        function add() {
            prompt.ask("New thing", "", name => { if (name) change(things.concat([{ id: ++lastId, box: box, name: name }]), "Made " + name) })
        }
        function rename(row) {
            if (row) prompt.ask("Rename", row.name, name => { if (name) change(things.map(t => t.id === row.id ? { id: t.id, box: t.box, name: name } : t), "Renamed") })
        }
        function remove(rows) { if (rows.length) change(things.filter(t => !rows.includes(t)), "Deleted " + some(rows)) }
        function take(rows, cut) {
            if (!rows.length) return
            clip = { ids: rows.map(r => r.id), cut: cut }
            keys.clearMarks()
            toast.show((cut ? "Cut " : "Copied ") + some(rows))
        }
        function paste() {
            // The things as they are now: renamed since, or gone
            const rows = things.filter(t => clip.ids.includes(t.id))
            if (!rows.length) return
            change(things.filter(t => !clip.cut || !rows.includes(t)).concat(rows.map(r => ({ id: clip.cut ? r.id : ++lastId, box: box, name: r.name }))),
                   (clip.cut ? "Moved " : "Pasted ") + some(rows))
            if (clip.cut) clip = { ids: [], cut: false }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            AppKeys {
                id: keys
                app: "example"
                c: win.look
                sheet: sheet; sidebar: nav; list: list; search: search; goTo: goTo
                navCount: win.boxes.length; navIndex: win.box
                onNavPicked: i => win.box = i
                rows: win.shown; index: win.index
                onPicked: i => win.index = i
                does: ({
                    open: row => { if (row) toast.show("Opened " + row.name) },
                    "new": () => win.add(),
                    rename: row => win.rename(row),
                    "delete": rows => win.remove(rows),
                    cut: rows => win.take(rows, true),
                    copy: rows => win.take(rows, false),
                    paste: () => win.paste(),
                    undo: () => toast.act()
                })
            }

            AppSidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : 220
                Layout.fillWidth: keys.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                title: "Example"
                Repeater {
                    model: win.boxes
                    delegate: AppNavRow {
                        required property string modelData
                        required property int index
                        c: win.look
                        glyph: "box"; label: modelData
                        count: String(win.things.filter(t => t.box === index).length)
                        selected: win.box === index
                        active: nav.activeFocus
                        onClicked: { win.box = index; keys.toList() }
                    }
                }
                Item { Layout.fillHeight: true }
            }

            ColumnLayout {
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10
                AppPageHeader {
                    id: header
                    Layout.fillWidth: true
                    c: win.look
                    title: win.boxes[win.box]
                    AppHeaderButton { c: win.look; visible: !keys.navShown; glyph: "panel-left"; tip: "Boxes"; keys: "Tab"; tipAlign: "right"; onClicked: keys.toSidebar() }
                    AppButton { c: win.look; large: true; strong: true; glyph: "plus"; label: "New"; tip: "New thing"; tipAlign: "right"; keys: "n"; onClicked: win.add() }
                }
                AppSearchField {
                    id: search
                    Layout.fillWidth: true
                    Layout.leftMargin: header.indent
                    Layout.rightMargin: header.indent
                    c: win.look
                }
                ListView {
                    id: list
                    TouchScroll { view: list }
                    AppBlankTap { view: list; onBlank: keys.clearMarks() }
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.leftMargin: win.look.inset
                    Layout.rightMargin: win.look.inset
                    focus: true
                    clip: true
                    spacing: 1
                    model: win.shown
                    currentIndex: win.index
                    delegate: AppRow {
                        required property var modelData
                        required property int index
                        c: win.look
                        width: list.width
                        height: 36
                        selected: win.index === index
                        checked: keys.isMarked(modelData)
                        active: list.activeFocus
                        Text {
                            textFormat: Text.PlainText
                            anchors.verticalCenter: parent.verticalCenter
                            x: win.look.rowPad
                            text: modelData.name
                            color: win.look.text; font.family: win.look.font; font.pixelSize: Theme.size.text
                        }
                        TapHandler { onTapped: { win.index = index; keys.toList() } }
                    }
                }
            }
        }

        AppPrompt { id: prompt; behind: content; c: win.look; onClosed: list.forceActiveFocus() }
        AppGoTo {
            id: goTo
            c: win.look
            placeholder: "Go to a box"
            places: () => win.boxes.map((name, i) => ({ text: name, glyph: "box", box: i }))
            onPicked: place => { win.box = place.box; keys.toList() }
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // Where it is, over a restart, an update or a crash: which box, which thing. `rest` is what stays after the user's own
    // close. The things are here from the start; an app that reads its rows first sets wait, and calls done() after
    AppPlace {
        id: place
        name: "example"
        state: ({ box: win.box, thing: win.shown[win.index] ? win.shown[win.index].id : 0 })
        rest: ({ box: win.box })
        onLoaded: kept => {
            if (!kept) return
            win.box = Math.max(0, Math.min(win.boxes.length - 1, kept.box || 0))
            win.index = Math.max(0, win.shown.findIndex(t => t.id === kept.thing))      // gone meanwhile: the first
        }
    }
    // `example restart` (kit/app.sh) asks this first: the place is written, and comes back whole
    IpcHandler {
        target: "leave"
        function quit(): void { place.leave(); Qt.quit() }
    }
    AppReload {}
}

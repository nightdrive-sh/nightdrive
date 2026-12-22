import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The songs in Studio's folder (~/Music/Studio), newest first: a click opens one. New song starts an empty one with a
// drum, a bass, a keys and a lead track; Demo song writes the first song a new user gets again, under a free name.
// Each song has Rename, Duplicate and Move to Trash, in its right click's menu and on the kit's keys (#5301):
// SongFiles.qml does them. The open song's row is filled; the keys' cursor is the picked row. At the kit's larger sizes,
// as the transport bar (#5316): a heading, large buttons, taller rows in the main text's size, the menu's rows too.
// Under the list, Sync songs to Hub (HubSync.qml, #5328).
AppPanel {
    id: panel
    property var songs: []
    property string current: ""
    property string folder: ""
    property int cursor: -1
    property int editing: -1                 // the row being renamed in place
    property string wanted: ""               // a song to put the cursor on once the list has it (a copy, a rename)
    property bool hubOn: false               // Sync songs to Hub (HubSync.qml, #5328)
    property bool hubSet: false
    property string hubError: ""             // the last sync's trouble, in place of the line beside the switch
    signal hubToggled(bool on)
    signal open(string path)
    signal newSong()
    signal demoSong()
    signal duplicate(string path)
    signal rename(string path, string name)
    signal trash(string path)
    signal done()
    cardWidth: 560
    onOutsideTapped: done()
    onVisibleChanged: if (visible) { editing = -1; cursor = indexOf(current); forceActiveFocus() }
    onSongsChanged: {
        const i = wanted ? indexOf(wanted) : -1
        if (i >= 0) { cursor = i; wanted = "" }
        else cursor = Math.min(cursor, songs.length - 1)
        if (cursor >= 0) list.positionViewAtIndex(cursor, ListView.Contain)
    }

    function indexOf(path) { return songs.findIndex(s => s.path === path) }
    function pick(path) { wanted = path; onSongsChanged() }
    function at() { return cursor >= 0 && cursor < songs.length ? songs[cursor] : null }
    function step(d) {
        if (!songs.length) return
        cursor = Math.max(0, Math.min(songs.length - 1, c.stepFrom(list, cursor, d)))
        list.positionViewAtIndex(cursor, ListView.Contain)
    }
    function act(id, s) {
        if (!s) return
        if (id === "open") panel.open(s.path)
        else if (id === "rename") editing = indexOf(s.path)
        else if (id === "duplicate") panel.duplicate(s.path)
        else if (id === "trash") panel.trash(s.path)
    }

    // The kit's shared keys (kit/SharedKeys.js): j k move, l o ⏎ open, r F2 rename, d Del ⌘⌫ to the trash, n new;
    // ⌘D duplicates, as it does a track in Studio (Ctrl D: ⌘D is Hyprland's and doesn't reach the window)
    // gg: the first song, as Home
    property bool gPending: false
    Timer { id: gTimer; interval: 800; onTriggered: panel.gPending = false }
    Keys.onPressed: e => {
        c.moved(e)
        const k = e.key, t = e.text, ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const gg = gPending && t === "g"
        gPending = false
        if (k === Qt.Key_Escape) panel.done()
        else if (ctrl && k === Qt.Key_D) act("duplicate", at())
        else if (ctrl && k === Qt.Key_Backspace) act("trash", at())
        else if (ctrl) return
        else if (k === Qt.Key_Down || t === "j") step(1)
        else if (k === Qt.Key_Up || t === "k") step(-1)
        else if (t === "g" && !gg) { gPending = true; gTimer.restart() }
        else if (k === Qt.Key_Home || gg) { cursor = songs.length ? 0 : -1; list.positionViewAtBeginning() }
        else if (k === Qt.Key_End || t === "G") { cursor = songs.length - 1; list.positionViewAtEnd() }
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || t === "l" || t === "o") act("open", at())
        else if (t === "r" || k === Qt.Key_F2) act("rename", at())
        else if (t === "d" || k === Qt.Key_Delete) act("trash", at())
        else if (t === "n") panel.newSong()
        else return
        e.accepted = true
    }

    RowLayout {
        width: parent.width
        spacing: 6
        Text {
            text: "Songs"; font.family: panel.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold; color: panel.c.title; Layout.fillWidth: true
            // The menu's parts, of no size, are kept in the title rather than in the panel's column, where each would
            // add the column's spacing; the menu draws over the window when open (AppMenu's layer)
            Item { id: spot; width: 1; height: 0 }
            AppMenu {
                id: menu
                c: panel.c
                search: false
                menuWidth: 240
                onPicked: item => panel.act(item.id, panel.menuSong)
            }
        }
        AppButton { c: panel.c; large: true; glyph: "sparkles"; label: "Demo song"; quiet: true; tip: "The song Studio starts with, again, beside yours"; onClicked: panel.demoSong() }
        AppButton { c: panel.c; large: true; glyph: "plus"; label: "New song"; keys: "⌘N"; tip: "An empty song"; onClicked: panel.newSong() }
    }
    ListView {
        id: list
        width: parent.width
        height: Math.min(440, contentHeight)
        clip: true
        model: panel.songs
        spacing: 2
        delegate: AppRow {
            id: row
            required property var modelData
            required property int index
            width: ListView.view.width
            height: 44
            c: panel.c
            checked: modelData.path === panel.current
            selected: index === panel.cursor
            active: true
            Text {
                visible: panel.editing !== row.index
                anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                anchors.right: when.left; anchors.rightMargin: 10
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: row.modelData.name
                font.family: panel.c.font; font.pixelSize: Theme.size.text; color: panel.c.text
            }
            TextInput {
                visible: panel.editing === row.index
                anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter
                anchors.right: when.left; anchors.rightMargin: 10
                clip: true
                text: row.modelData.name
                font.family: panel.c.font; font.pixelSize: Theme.size.text; color: panel.c.title
                selectionColor: panel.c.textSel; selectedTextColor: panel.c.textSelText
                onVisibleChanged: if (visible) { text = row.modelData.name; forceActiveFocus(); selectAll() }
                // ⏎ taken here, not through onAccepted: it went on to the panel's keys too, which opened the song
                // under its old name while the rename was on its way
                Keys.onPressed: e => {
                    if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                        panel.editing = -1
                        panel.rename(row.modelData.path, text)
                    } else if (e.key === Qt.Key_Escape) panel.editing = -1
                    else return
                    e.accepted = true
                    panel.forceActiveFocus()
                }
                onActiveFocusChanged: if (!activeFocus && panel.editing === row.index) panel.editing = -1
            }
            Text {
                id: when
                anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                text: new Date(row.modelData.modified * 1000).toLocaleDateString(Qt.locale(), "d MMM")
                font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.faint
            }
            TapHandler { onTapped: if (panel.editing !== row.index) panel.open(row.modelData.path) }
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: ev => { panel.cursor = row.index; panel.menuAt(row, ev.position, row.modelData) }
            }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
    // Sync songs to Hub (#5328): each song as AAC on the Hub a minute after its edits, for Companion's Studio view
    Row {
        spacing: 12
        width: parent.width
        AppCheck {
            id: hubCheck
            c: panel.c
            label: "Sync songs to Hub"
            on: panel.hubOn
            onToggled: panel.hubToggled(on)
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - hubCheck.width - parent.spacing
            elide: Text.ElideRight
            color: panel.hubOn && panel.hubError ? Theme.danger : panel.c.faint
            text: panel.hubOn && panel.hubError ? panel.hubError : panel.hubOn ? (panel.hubSet ? "Play them in Companion" : "No Hub set up: they wait in this computer's Hub folder")
                              : (panel.hubSet ? "Off: this computer's songs aren't on the Hub" : "With a Hub, play them in Companion")
            font.family: panel.c.font; font.pixelSize: Theme.size.body
        }
    }
    // The i-th song's menu, as a right click at its middle gives it: for checks and pictures over IPC (shell.qml)
    function menuFor(i) {
        const row = list.itemAtIndex(i)
        if (!row) return false
        cursor = i
        menuAt(row, Qt.point(row.width / 2, row.height / 2), songs[i])
        return true
    }
    // A song's menu, ordered as every app's (kit/README.md › menus): open, then renaming and copying, last the trash
    property var menuSong: null
    function menuAt(item, pos, s) {
        menuSong = s
        spot.parent = item
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: its corner at the pointer
        spot.y = pos.y
        menu.open(spot, [
            { id: "open", text: "Open", glyph: "folder-open", keys: "⏎" },
            { id: "rename", text: "Rename", glyph: "pencil", keys: "r", line: true },
            { id: "duplicate", text: "Duplicate", glyph: "copy", keys: "⌘D" },
            { id: "trash", text: "Move to Trash", glyph: "trash-2", keys: "d", line: true }
        ])
    }
}

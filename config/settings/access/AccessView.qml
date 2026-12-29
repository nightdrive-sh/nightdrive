import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Words.js" as Words

// Claude › Access (Dashboard #1831, a page of Settings since #5723; ViewPane.qml): what Claude Code may do on this desktop
// through Nightdrive's tools. The level at the top (LevelBar); then a row per area (AreaRow) with Read, Modify and
// Delete, each Allow, Ask or No in a drop-down (RightMenu), and the picked row's choices in plain words under it; More ›
// shows an area in full (AreaPanel). What applies, and every write, is config/mcp/access.py's (Store).
// This file holds the view together: its part in the window's keys, and the level's question.
ColumnLayout {
    id: view
    required property QtObject c
    required property Item behind               // the window's content, off under a panel
    required property Store store               // what applies, and the writes: kept beyond the view
    required property Item over                 // what the panels and the drop-down fill: the window
    spacing: 14

    // The view's part in the window's keys (ViewPane.qml). The areas are a grid: ← → h l go among a row's rights
    readonly property Item list: grid
    readonly property var rows: store.areas
    readonly property int index: cur
    function pick(i) { pickRow(i) }
    function open() { openAt(cur, col) }
    readonly property string at: areas[cur] ? areas[cur].id : ""      // what show() takes to come back here
    signal leaving()                               // back to the page: ← or h on the first column
    readonly property var own: ({
        "←": e => sideways(-1, e), "→": e => sideways(1, e), h: e => sideways(-1, e), l: e => sideways(1, e),
        "⇧←": () => moveCol(-1), "⇧→": () => moveCol(1),
        Space: () => openAt(cur, col), "⇧Space": () => openAt(cur, col),
        i: () => openAt(cur, 3),
        "1": () => choose("allow"), "2": () => choose("ask"), "3": () => choose("no")
    })
    readonly property var ownRepeats: ["h", "l"]
    // A held key stops at the first column, as it would go on out of the page
    function sideways(d, e) { if (!moveCol(d) && d < 0 && !e.isAutoRepeat) leaving() }
    // Opened on an area ("mail") or its details ("screen details"): its own choices, the apps Claude sees without asking.
    // Before the areas are read it waits for them
    property string wanted: ""
    function show(what) {
        if (!areas.length) { wanted = what; return }
        wanted = ""
        const [id, details] = what.split(" "), i = areas.findIndex(a => a.id === id)
        if (i < 0) return
        pickRow(i)
        if (details === "details") openAt(i, 3)
    }
    // Once the list has them too: a currentIndex past its rows goes back to the first
    onAreasChanged: if (wanted && areas.length) Qt.callLater(() => { if (wanted) show(wanted) })

    readonly property bool tight: width < 600
    readonly property int cellWidth: tight ? 62 : 112
    // What the cells and More leave for the names (AreaRow's 12 px at both sides)
    readonly property int nameWidth: Math.max(90, Math.min(280, width - 24 - 3 * cellWidth - (tight ? 34 : 90)))
    property int cur: 0                         // the picked area
    property int col: 0                         // its column: 0–2 Read, Modify, Delete; 3 the panel
    property string askLevel: ""                // a level waiting for its yes (it would undo the user's own choices)
    readonly property var areas: store.areas

    function rights(i) { return areas[i] ? areas[i].rights : {} }
    // The column on a right the row has, nearest to where it was: a row without Delete doesn't hold the keys on a dash
    function fitCol() {
        if (col === 3) return
        const r = rights(cur)
        for (let d = 0; d < 3; d++)
            for (const c of [col - d, col + d])
                if (c >= 0 && c <= 2 && r[Words.RIGHTS[c]]) { col = c; return }
        col = 3
    }
    // Whether there was a column that way
    function moveCol(d) {
        const r = rights(cur)
        let c = col
        do { c += d } while (c >= 0 && c <= 2 && !r[Words.RIGHTS[c]])
        if (c < 0 || c > 3) return false
        col = c
        return true
    }
    function pickRow(i) { cur = Math.max(0, Math.min(i, areas.length - 1)); fitCol(); grid.positionViewAtIndex(cur, ListView.Contain) }

    // The drop-down under the cell, or the panel for ›
    function openAt(i, c, cell) {
        pickRow(i)
        col = c
        if (c === 3) { panel.area = areas[cur]; panel.forceActiveFocus(); return }
        const info = rights(cur)[Words.RIGHTS[c]]
        if (!info) return
        const row = grid.itemAtIndex(cur)
        const at = (cell || (row && row.cellAt(c)))
        const p = at ? at.mapToItem(view.over, 0, at.height + 4) : Qt.point(over.width / 2, over.height / 2)
        menu.show(areas[cur].name, Words.RIGHTS[c], info, p.x, p.y)
    }
    function choose(value) {
        const info = rights(cur)[Words.RIGHTS[col]]         // none on the details
        if (info && info.choices.indexOf(value) >= 0 && info.value !== value)
            store.set(areas[cur].id, Words.RIGHTS[col], value)
        grid.forceActiveFocus()
    }
    // A level replaces the user's own choices: with some, it asks first
    function level(id) {
        if (!store.now) return
        if (store.now.own > 0) { askLevel = id; question.forceActiveFocus() }
        else if (id !== store.now.level) store.setLevel(id)
    }

    // Shortcuts, not AppKeys' own: they work over an area's details too, but not with
    // the search's hits in the view's place
    Shortcut { sequences: ["Ctrl+1", "Meta+1"]; enabled: view.visible; onActivated: view.level("strict") }
    Shortcut { sequences: ["Ctrl+2", "Meta+2"]; enabled: view.visible; onActivated: view.level("normal") }
    Shortcut { sequences: ["Ctrl+3", "Meta+3"]; enabled: view.visible; onActivated: view.level("open") }

    LevelBar {
        Layout.fillWidth: true
        Layout.leftMargin: view.c.rowPad; Layout.rightMargin: view.c.rowPad
        c: view.c
        level: store.now ? store.now.level : ""
        own: store.now ? store.now.own : 0
        onPicked: id => view.level(id)
    }
    Text {   // a write that failed, or what applies that couldn't be read back (#4734)
        visible: text !== ""
        Layout.fillWidth: true
        Layout.leftMargin: view.c.rowPad; Layout.rightMargin: view.c.rowPad
        text: store.error || store.readError
        wrapMode: Text.Wrap
        color: view.c.danger
        font { family: view.c.font; pixelSize: Theme.size.body }
    }
    Text {
        visible: store.failed || !!(store.now && store.now.problem)
        Layout.fillWidth: true
        Layout.leftMargin: view.c.rowPad; Layout.rightMargin: view.c.rowPad
        text: store.failed ? "Access can't be read: see `nightdrive mcp access` in a terminal."
                           : store.now ? store.now.problem || "" : ""
        wrapMode: Text.Wrap
        color: view.c.danger
        font { family: view.c.font; pixelSize: Theme.size.body }
    }

    Repeater {
        model: store.warnings
        Text {
            required property string modelData
            Layout.fillWidth: true
            Layout.leftMargin: view.c.rowPad; Layout.rightMargin: view.c.rowPad
            text: modelData
            wrapMode: Text.Wrap
            color: view.c.danger
            font { family: view.c.font; pixelSize: Theme.size.body }
        }
    }

    // The columns' names, over the cells
    Row {
        Item { width: view.nameWidth + 12; height: 1 }
        Repeater {
            model: Words.RIGHTS
            Text {
                required property string modelData
                width: view.cellWidth
                text: Words.RIGHT_NAMES[modelData]
                color: view.c.dim
                font { family: view.c.font; pixelSize: Theme.size.body; weight: Theme.weight.demibold }
            }
        }
    }
    ListView {
        id: grid
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 2
        focus: true
        boundsBehavior: Flickable.StopAtBounds
        model: view.areas
        currentIndex: view.cur
        keyNavigationEnabled: false     // Ctrl ↑ ↓, which the keys below leave alone, moved it apart from cur (#5667)
        delegate: AreaRow {
            required property var modelData
            area: modelData
            c: view.c
            nameWidth: view.nameWidth
            cellWidth: view.cellWidth
            selected: index === view.cur
            active: grid.activeFocus
            col: view.col
            tight: view.tight
            onCellClicked: (c, cell) => { if (c < 0) view.pickRow(index); else view.openAt(index, c, cell) }
        }
    }
    Text {
        Layout.fillWidth: true
        Layout.leftMargin: view.c.rowPad; Layout.rightMargin: view.c.rowPad
        text: "A dot marks a choice of your own, apart from the level. " + (view.tight ? "›" : "More ›") + ": an area's tools and its own choices."
        wrapMode: Text.Wrap
        color: view.c.faint
        font { family: view.c.font; pixelSize: Theme.size.small }
    }

    readonly property bool menuShown: menu.visible      // no going back under it (shell.qml's AppMouseNav)
    RightMenu {
        id: menu
        parent: view.over
        c: view.c
        onChosen: value => view.choose(value)
        onClosed: grid.forceActiveFocus()
    }
    AreaPanel {
        id: panel
        parent: view.over
        c: view.c
        access: store
        behind: view.behind
        onAreaChanged: if (area === null) grid.forceActiveFocus()
    }
    // Going to a level puts the user's own choices back to it: say so before it happens
    AppPanel {
        id: question
        parent: view.over
        c: view.c
        behind: view.behind
        visible: view.askLevel !== ""
        cardWidth: 460
        onOutsideTapped: { view.askLevel = ""; grid.forceActiveFocus() }
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { store.setLevel(view.askLevel); view.askLevel = "" }
            else if (e.key === Qt.Key_Escape) view.askLevel = ""
            else return
            e.accepted = true
            grid.forceActiveFocus()
        }
        Text {
            width: parent.width
            text: "Use " + ((Words.LEVELS.find(l => l.id === view.askLevel) || {}).name || "") + "?"
            color: view.c.title
            font { family: view.c.font; pixelSize: Theme.size.lead; weight: Theme.weight.demibold }
        }
        Text {
            width: parent.width
            // Lists that hide stay as they are (#4736): a level going back to its own would show what they hide
            readonly property int kept: store.now ? store.now.kept || 0 : 0
            readonly property int own: store.now ? store.now.own : 0
            text: (own === 1 ? "Your own choice goes back to the level's."
                             : own > 1 ? "Your " + own + " own choices go back to the level's." : "")
                  + (kept > 0 ? (own > 0 ? " " : "") + "What you hide from Claude stays hidden." : "")
            wrapMode: Text.Wrap
            color: view.c.text
            font { family: view.c.font; pixelSize: Theme.size.text }
        }
        Row {
            spacing: 16
            AppKeyAction { c: view.c; keys: "⏎"; label: "Use it"; onClicked: { store.setLevel(view.askLevel); view.askLevel = ""; grid.forceActiveFocus() } }
            AppKeyAction { c: view.c; keys: "Esc"; label: "Keep mine"; onClicked: { view.askLevel = ""; grid.forceActiveFocus() } }
        }
    }
    // Gone while a panel was up (`settings sound` in a terminal): the content comes back on with it
    Component.onDestruction: view.behind.enabled = true
}

import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// An app's settings over its window (⌘,), laid out as Nightdrive's own Settings. Without pages it is one page of rows, as high as they are. With
// them the pages are in a sidebar, and the picked one's rows beside it under its name: one size on every page, so that nothing jumps when the
// page changes; a longer page scrolls. In a narrow window the pages are tabs under the name, and the panel is as high as the page. What is put
// inside is the page's: AppSettingsSection with its AppSettingsRows. README.md, An app's settings, says when which, and how it is worded.
//
// The keys are done here, the same in every app: ↑ ↓ (j k) go from row to row, ⏎ or Space changes the row, ← → its choice, Tab (← too) goes
// to the sidebar or the tabs and back, 1–9 pick a page, Esc and ⌘, close. keys, a function of the key's event, sees them before the rows
// do: a page's own letters, and ⏎ while it asks something. It returns true for what it takes.
AppPanel {
    id: root
    property string title: "Settings"
    property var pages: []                  // [{ id, name, short (the tab's), glyph, tone: "warn" or "bad" for a dot: it needs the user }]
    property string page: pages.length ? pages[0].id : ""
    default property alias rows: body.data
    signal picked(string id)
    signal closeAsked()
    property var keys: null                 // function(event): true when the page took it
    readonly property bool settingsFrame: true
    readonly property bool single: pages.length < 2
    readonly property bool narrow: single || width < 640        // no sidebar beside the page
    readonly property int at: Math.max(0, pages.findIndex(p => p.id === page))
    readonly property real room: height - 2 * margin
    cardWidth: single ? 560 : 860
    padX: 0; padY: 0
    onOutsideTapped: closeAsked()
    onPageChanged: begin()
    onVisibleChanged: if (visible) { aside = false; begin(); forceActiveFocus() }

    // The row the keys are on (an AppSettingsStop, or what does as one), and whether they are in the sidebar or the tabs instead
    property Item stop: null
    property bool aside: false
    property real stopY: -1                 // where it was, for the one nearest to it when it goes
    function stops() {
        const found = []
        const look = it => {
            if (!it.visible) return
            if (it.settingsStop === true) found.push(it)
            else for (const child of Array.from(it.children)) look(child)
        }
        look(body)
        return found
    }
    function pick(it) {
        if (stop && stop !== it) stop.current = false
        stop = it
        if (!it) { stopY = -1; return }
        it.frame = root
        it.current = true
        stopY = it.mapToItem(body, 0, 0).y
    }
    function begin() { flick.contentY = 0; pick(null); Qt.callLater(settle) }
    // Rows come and go as the settings change: the keys stay on theirs, or go to the one nearest to where it was
    function settle() {
        if (!visible) return
        const all = stops()
        if (stop && all.includes(stop)) stopY = stop.mapToItem(body, 0, 0).y
        else pick((stopY < 0 ? all.find(it => it.picked === true) || all[0] : all.find(it => it.mapToItem(body, 0, 0).y >= stopY) || all[all.length - 1]) || null)
        return all
    }
    function reveal(it, room) {
        const y = it.mapToItem(body, 0, 0).y, end = y + it.height + room - flick.height
        if (y - room < flick.contentY) flick.contentY = Math.max(0, y - room)
        else if (end > flick.contentY) flick.contentY = Math.min(Math.max(0, flick.contentHeight - flick.height), end)
    }
    function go(it) { pick(it); aside = false; forceActiveFocus(); reveal(it, 12) }
    function scroll(by) { flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + by * flick.height * 0.6)) }
    function step(by) {
        const all = settle(), to = all[all.indexOf(stop) + by]
        // The rest of a row higher than the page first, and past the last one the words under it
        const y = stop ? stopY - flick.contentY : 0, past = !!stop && (by > 0 ? y + stop.height > flick.height + 1 : y < -1)
        if (!to || past) { forceActiveFocus(); if (flick.interactive) scroll(by); return }
        go(to)
        if (by < 0 && to === all[0]) flick.contentY = 0         // its heading too
    }

    NavKeys { id: nav }
    function asideKey(e) {
        const k = e.key
        if (k === Qt.Key_Escape || !nav.plain(e)) return false
        // The tabs are side by side: ← → among them, ↓ to the rows
        if (narrow) {
            const by = k === Qt.Key_Right || k === Qt.Key_L ? 1 : k === Qt.Key_Left || k === Qt.Key_H ? -1 : 0
            if (by) { const to = pages[at + by]; if (to) picked(to.id); return true }
            if (k === Qt.Key_Up || k === Qt.Key_K) return true
            if ([Qt.Key_Down, Qt.Key_J, Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab].includes(k)) { aside = false; return true }
        }
        const to = nav.row(e, at, pages.length)
        if (to >= 0) { if (to !== at) picked(pages[to].id); return true }
        if (!nav.leaves(e) && k !== Qt.Key_Space) return false
        aside = false
        return true
    }
    function rowKey(e) {
        const k = e.key
        if (!nav.plain(e)) return false
        if (k === Qt.Key_Down || k === Qt.Key_J) step(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) step(-1)
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { aside = !single; forceActiveFocus() }
        else if (k >= Qt.Key_1 && k <= Qt.Key_9) { const to = pages[k - Qt.Key_1]; if (to && to.id !== page) picked(to.id) }
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) { settle(); if (stop) { reveal(stop, 12); stop.act() } }
        else if (k === Qt.Key_Left || k === Qt.Key_H) { settle(); if (!(stop && stop.turn(-1))) aside = !single }
        else if (k === Qt.Key_Right || k === Qt.Key_L) { settle(); if (stop) stop.turn(1) }
        else {
            const all = settle(), to = nav.row(e, all.indexOf(stop), all.length)
            if (to < 0) return false
            if (all[to] !== stop) go(all[to])
        }
        return true
    }
    Keys.onPressed: e => {
        c.moved(e)
        const at = Window.activeFocusItem, k = e.key
        const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        // What a field leaves alone: ↑ ↓ go on to the next row, and nothing else is the rows'
        const typing = !!at && at !== root && typeof at.cursorPosition === "number"
        if (cmd && k === Qt.Key_Comma) { if (!e.isAutoRepeat) closeAsked() }
        else if (cmd || e.isAutoRepeat && ![Qt.Key_Up, Qt.Key_Down, Qt.Key_J, Qt.Key_K].includes(k)) return
        else if (typing && ![Qt.Key_Up, Qt.Key_Down, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Escape].includes(k)) return
        else if (!typing && aside && asideKey(e)) {}
        else if (!typing && keys && keys(e)) {}
        else if (k === Qt.Key_Escape) closeAsked()
        else if (aside || !rowKey(e)) return
        e.accepted = true
    }

    // A field that takes the keys (Tab, the page's own call) comes into sight, as AppPanel does in a column of its own
    function showField() {
        const it = Window.activeFocusItem
        let of = null
        for (let q = it; q; q = q.parent) {
            if (q.settingsStop === true) of = q
            if (q !== body) continue
            // However the field got the keys (a click, a page's letter), its row is the one they are on now
            aside = false
            if (of) pick(of)
            reveal(it, 24)
            return
        }
    }
    Connections { target: root.Window.window; enabled: root.visible; function onActiveFocusItemChanged() { Qt.callLater(root.showField) } }

    Item {
        width: parent.width
        height: Math.min(root.room, root.narrow ? pane.begins + body.implicitHeight + 24 : 500)
        Rectangle {
            id: side
            visible: !root.narrow
            width: 226; height: parent.height
            topLeftRadius: root.cardRadius; bottomLeftRadius: root.cardRadius
            color: Qt.rgba(root.c.raised.r, root.c.raised.g, root.c.raised.b, 0.55)
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: root.c.divider }
            AppTitle { x: 24; y: 24; c: root.c; text: root.title }
            ColumnLayout {
                y: 66; width: parent.width - 1
                spacing: 2
                Repeater {
                    model: root.pages
                    AppNavRow {
                        id: row
                        required property var modelData
                        c: root.c
                        glyph: modelData.glyph; label: modelData.name; selected: modelData.id === root.page; active: root.aside
                        labelInset: dot.visible ? 14 : 0
                        onClicked: { root.aside = false; root.picked(modelData.id) }
                        AppSettingsDot { id: dot; anchors { right: parent.right; rightMargin: 13; verticalCenter: parent.verticalCenter } c: root.c; tone: row.modelData.tone || "" }
                    }
                }
            }
        }
        Item {
            id: pane
            readonly property int side_: root.width < 640 ? 20 : 26
            readonly property real begins: tabs.visible ? tabs.y + tabs.height + 14 : 64
            x: root.narrow ? 0 : side.width
            width: parent.width - x; height: parent.height
            Text {
                x: pane.side_; y: 22
                width: close.x - x - 8; elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.single ? root.title : root.pages[root.at].name
                font.family: root.c.font; font.pixelSize: Theme.size.titleCompact; font.weight: Theme.weight.demibold; color: root.c.title
            }
            AppIconButton { id: close; x: parent.width - width - 14; y: 20; implicitWidth: 30; implicitHeight: 30; radius: 8; c: root.c; glyph: "x"; glyphSize: 17; tip: "Close"; keys: "Esc"; tipAlign: "right"; onClicked: root.closeAsked() }
            AppSegments {
                id: tabs
                visible: root.narrow && !root.single
                x: pane.side_; y: 62; width: parent.width - 2 * x
                fills: true
                c: root.c
                border.color: root.aside ? c.primary : c.line
                options: root.single ? [] : root.pages.map(p => ({ label: p.short || p.name }))
                current: root.at
                onPicked: i => { root.aside = false; root.picked(root.pages[i].id) }
            }
            Flickable {
                id: flick
                y: pane.begins; width: parent.width; height: parent.height - y
                contentHeight: body.implicitHeight + 24
                interactive: contentHeight > height + 0.5
                clip: interactive
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick
                TouchScroll { view: flick; enabled: flick.interactive }
                Column { id: body; x: pane.side_; width: flick.width - 2 * x; spacing: 14 }
            }
            Rectangle { visible: flick.interactive && flick.contentY > 1; y: flick.y; width: parent.width; height: 1; color: root.c.divider }
            Rectangle {
                visible: flick.interactive
                x: parent.width - 6; width: 3; radius: 1.5
                y: flick.y + flick.visibleArea.yPosition * flick.height
                height: Math.max(16, flick.visibleArea.heightRatio * flick.height)
                color: root.c.line
            }
        }
    }
}

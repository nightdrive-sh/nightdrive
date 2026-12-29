import QtQuick
import qs

// The keys of a window, shown by ? or Ctrl+? (GNOME's key for an app's shortcuts) until any other key. The window passes
// its key events to pressed(): the keys its own handlers leave alone (Ctrl+? among them, and ? from where nothing takes
// it). No ⌘ hold: ⌘ drags windows and starts the apps' shortcuts, so a hold showed the sheet by accident. Nightdrive's apps
// (Mail, Deck) share it, with the rest of the apps' kit (README.md).
Rectangle {
    id: root
    required property QtObject c
    readonly property bool ownsSwipe: true      // no going back under it (AppSwipeNav)
    property var groups: []             // [{ title, keys: [[key, what], …] }, …]
    // The keys stay their size, as small ones are hard to read. In a wide window the groups go into side-by-side columns,
    // in their order and never split, balanced in height: two when two show them all (a card wider than tall), else the
    // fewest that do, else the most that fit, which scroll least (#3958). In a narrow window one column, where the
    // descriptions wrap rather than the keys shrinking. In a column every group's descriptions start on one line: after
    // the column's widest keys, not each group's own.
    readonly property real gapX: 56     // between columns
    readonly property real gapY: 32     // between groups in a column
    readonly property var layout: {
        const n = groupRows.count, gs = []
        for (let i = 0; i < n; i++) {
            const g = groupRows.itemAt(i)
            if (!g) return { cols: [], x: [], y: [], col: [], w: 0, h: 0 }
            gs.push({ key: g.keyWidth, text: g.textWidth, h: g.implicitHeight })
        }
        // A column of groups a..b-1: its height, and its width with one key column for all of them
        const column = (a, b) => {
            let key = 0, text = 0, h = (b - a - 1) * gapY
            for (let i = a; i < b; i++) { key = Math.max(key, gs[i].key); text = Math.max(text, gs[i].text); h += gs[i].h }
            return { from: a, to: b, key: key, w: key + 20 + text, h: h }
        }
        const tall = cols => cols.reduce((m, c) => Math.max(m, c.h), 0)
        const wide = cols => cols.reduce((s, c) => s + c.w, 0) + (cols.length - 1) * gapX
        const better = (p, q) => tall(p) < tall(q) || (tall(p) === tall(q) && wide(p) < wide(q))
        // The split of groups a.. into k columns with the lowest tallest column, then the narrowest
        const memo = {}
        const split = (a, k) => {
            const id = a + "," + k
            if (memo[id]) return memo[id]
            let best = null
            if (k === 1) best = { cols: [column(a, n)] }
            else for (let b = a + 1; b <= n - k + 1; b++) {
                const rest = split(b, k - 1), cols = [column(a, b)].concat(rest.cols)
                if (!best || better(cols, best.cols)) best = { cols: cols }
            }
            return memo[id] = best
        }
        let cols = n ? split(0, 1).cols : []
        if (!narrow && n > 1) {
            const roomW = width - 32 - 2 * pad, roomH = height - 32 - 2 * padV
            let pick = null
            for (let k = 2; k <= n; k++) {
                const c = split(0, k).cols
                if (wide(c) > roomW) break                       // more columns are only wider
                if (tall(c) <= roomH) { pick = c; break }
                if (!pick || tall(c) < tall(pick)) pick = c
            }
            if (pick) cols = pick
        }
        const out = { cols: cols, x: [], y: [], col: [], w: wide(cols), h: tall(cols) }
        let x = 0
        cols.forEach((c, ci) => {
            let y = 0
            for (let i = c.from; i < c.to; i++) { out.x[i] = x; out.y[i] = y; out.col[i] = ci; y += gs[i].h + gapY }
            x += c.w + gapX
        })
        return out
    }
    readonly property int columns: layout.cols.length
    // One column, its keys and descriptions side by side, too wide for the window: the card's sides close in, the keys
    // get 40 % of the width at most and a description wraps, going under keys too wide for theirs
    readonly property real keyAll: {
        let w = 0
        for (let i = 0; i < groupRows.count; i++) { const g = groupRows.itemAt(i); if (g) w = Math.max(w, g.keyWidth) }
        return w
    }
    readonly property real natural: {
        let w = 0
        for (let i = 0; i < groupRows.count; i++) { const g = groupRows.itemAt(i); if (g) w = Math.max(w, g.textWidth) }
        return keyAll + 20 + w
    }
    readonly property bool narrow: natural + 80 > width - 32
    readonly property int pad: narrow ? 24 : 40           // the card's sides
    readonly property int padV: narrow ? 24 : 36          // its top and bottom
    readonly property real room: width - 32 - 2 * pad      // a group's width in a narrow window
    property bool shown: false

    readonly property var modifierKeys: [Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta, Qt.Key_Super_L, Qt.Key_Super_R]
    function pressed(e) {
        if (e.key === Qt.Key_Question) { shown = !shown; e.accepted = true }
        else if (modifierKeys.indexOf(e.key) < 0) shown = false       // Shift, on the way to ?, keeps it
    }

    anchors.fill: parent
    visible: shown
    color: root.c.scrim
    onShownChanged: flick.contentY = 0
    FontMetrics { id: line; font.family: root.c.font; font.pixelSize: Theme.size.small }
    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: Math.max(height, card.height + 32)
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: flick }
        // A click outside the keys closes them; one on them keeps them
        Item {
            width: flick.width; height: flick.contentHeight
            // The click that closes it isn't also one on the window under it (#3934)
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: root.shown = false }
            PressGuard {}
            Rectangle {
                id: card
                MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }     // a click on the keys keeps them
                x: (parent.width - width) / 2
                y: Math.max(16, (parent.height - height) / 2)
                width: (root.narrow ? root.room : root.layout.w) + 2 * root.pad
                height: root.layout.h + 2 * root.padV
                radius: 14
                color: root.c.solid
                border.color: root.c.line
                Item {
                    id: grid
                    x: root.pad; y: root.padV
                    Repeater {
                        id: groupRows
                        model: root.groups
                        delegate: Column {
                            id: group
                            required property var modelData
                            required property int index
                            property real keyWidth: 0       // the group's widest keys
                            property real textWidth: 0      // its longest description, unwrapped
                            readonly property int col: root.layout.col[index] ?? 0
                            // Where the descriptions start: after the column's widest keys
                            readonly property real keyColumn: root.narrow ? Math.min(root.keyAll, root.room * 0.4)
                                                                          : (root.layout.cols[col]?.key ?? keyWidth)
                            x: root.layout.x[index] ?? 0
                            y: root.layout.y[index] ?? 0
                            width: root.narrow ? root.room : (root.layout.cols[col]?.w ?? keyWidth + 20 + textWidth)
                            spacing: 10
                            Text { textFormat: Text.PlainText; text: modelData.title; color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium; bottomPadding: 4 }
                            Repeater {
                                model: modelData.keys
                                delegate: Item {
                                    required property var modelData
                                    readonly property bool under: root.narrow && cap.implicitWidth > group.keyColumn
                                    width: group.width
                                    height: under ? 26 + what.height : Math.max(22, what.y + what.height)
                                    KeyCap {
                                        id: cap
                                        y: (22 - height) / 2
                                        c: root.c; keys: modelData[0]; tint: root.c.accent; or: true
                                        onImplicitWidthChanged: group.keyWidth = Math.max(group.keyWidth, implicitWidth)
                                    }
                                    Text {
                                        id: what
                                        textFormat: Text.PlainText
                                        x: group.keyColumn + 20
                                        y: parent.under ? 26 : (22 - line.height) / 2
                                        width: group.width - x
                                        // Wraps only in one narrow column: a wide one is as wide as its longest
                                        wrapMode: root.narrow ? Text.WordWrap : Text.NoWrap
                                        text: modelData[1]; color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
                                        onImplicitWidthChanged: group.textWidth = Math.max(group.textWidth, implicitWidth)
                                        Component.onCompleted: group.textWidth = Math.max(group.textWidth, implicitWidth)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

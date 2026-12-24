import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The review: the day's name and what it has over the list (AppPageHeader), Ask Claude and Settings at its right, then
// Overview as a grid of cards (SectionCard), or one part's rows in a list (ItemRow).
Item {
    id: root
    required property QtObject c
    required property QtObject store
    property bool active: false
    property bool navShown: true
    signal showNav()
    signal askClaude()
    signal settings()
    readonly property bool narrow: width < 560
    readonly property Flickable view: list.visible ? list : flick     // what scrolls (TodayKeep)

    function title() {
        const d = store.data ? store.data.date : new Date()
        return Regional.format(d, "long").replace(/\d{4}/, "").replace(/[, ]+$/, "").trim() || "Today"
    }
    // Only an error under the day's name (Jari 5.12.: the counts are the sidebar's, the header had too much)
    function subtitle() { return store.error }
    Connections {
        target: root.store
        function onIndexChanged() { Qt.callLater(root.reveal) }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        AppPageHeader {
            id: header
            Layout.fillWidth: true
            c: root.c
            title: root.title()
            subtitle: root.subtitle()
            AppHeaderButton {
                visible: !root.navShown
                c: root.c; glyph: "panel-left"; tip: "Views"; keys: "Tab"; tipAlign: "right"
                onClicked: root.showNav()
            }
            AppButton {
                c: root.c; large: true; glyph: "sparkles"; label: root.narrow ? "" : "Ask Claude"
                tip: "A review of the day from Claude, in Ask Claude"; keys: "⇧C"
                onClicked: root.askClaude()
            }
            AppHeaderButton {
                c: root.c; glyph: "settings"; tip: "Settings"; keys: "⌘,"; tipAlign: "right"
                onClicked: root.settings()
            }
        }

        // A part whole: its rows in one list
        ListView {
            id: list
            visible: root.store.view !== "all"
            TouchScroll { view: list }
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: root.c.inset
            Layout.rightMargin: root.c.inset
            Layout.topMargin: 6
            clip: true
            spacing: 1
            model: visible ? root.store.rows : null
            boundsBehavior: Flickable.StopAtBounds
            highlightFollowsCurrentItem: false
            delegate: ItemRow {
                required property int index
                width: ListView.view ? ListView.view.width : 0
                c: root.c
                r: root.store.rowData[index]
                rowIndex: index
                selected: index === root.store.index
                active: root.active
                onPicked: { root.store.pick(index); root.forceActiveFocus() }
                onOpened: root.store.open(index)
            }
            footer: Item { width: 1; height: 18 }
        }

        // Overview: a card per part, two columns where there is room, the cards of a row as high as each other
        Flickable {
            id: flick
            visible: root.store.view === "all"
            TouchScroll { view: flick }
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentHeight: grid.implicitHeight + 24
            boundsBehavior: Flickable.StopAtBounds
            GridLayout {
                id: grid
                x: root.c.inset + 6
                y: 8
                width: flick.width - 2 * x
                columns: width >= 720 ? 2 : 1
                columnSpacing: 14
                rowSpacing: 14
                Repeater {
                    model: flick.visible ? root.store.cards : []
                    delegate: SectionCard {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: (grid.width - grid.columnSpacing * (grid.columns - 1)) / grid.columns
                        Layout.alignment: Qt.AlignTop
                        c: root.c
                        store: root.store
                        card: modelData
                        active: root.active
                        onPicked: root.forceActiveFocus()
                    }
                }
            }
        }
    }

    // The picked row's item, in the list or a card: w's menu opens at it
    function rowItem(i) {
        if (store.view !== "all") return list.itemAtIndex(i)
        for (const ch of grid.children) if (ch.itemAt) { const it = ch.itemAt(i); if (it) return it }
        return null
    }
    // Overview's cards are a grid, as Calendar's days and Claude access's areas (#4458): ↑ ↓ go row by row in a
    // card and on from its end to the card below, ← → to the card beside. Store's cards are in the grid's order, row by
    // row, so the card below card n is n + columns.
    readonly property bool gridShown: store.view === "all"
    function cardOf(i) { return store.cards.findIndex(cd => i >= cd.first && i <= cd.last) }
    function pickable(n) {
        const cd = store.cards[n], out = []
        if (cd) for (let i = cd.first; i <= cd.last; i++) if (store.selectable(i)) out.push(i)
        return out
    }
    // ↓ (d 1) ↑ (d -1): the next row of the card, else the first (last) row of the nearest card below (above) that has any
    function vertical(d) {
        const n = cardOf(store.index)
        if (n < 0) return store.step(d)
        const own = pickable(n), p = own.indexOf(store.index) + d
        if (p >= 0 && p < own.length) { store.index = own[p]; return }
        for (let m = n + d * grid.columns; m >= 0 && m < store.cards.length; m += d * grid.columns) {
            const s = pickable(m)
            if (s.length) { store.index = d > 0 ? s[0] : s[s.length - 1]; return }
        }
    }
    // → (d 1) ← (d -1): the card beside, its row nearest the picked one's height. False when ← is past the left
    // column: the keys go to the sidebar then, as the kit's back.
    function sideways(d) {
        const n = cardOf(store.index)
        if (n < 0) return d > 0
        const col = n % grid.columns
        if (d < 0 && col === 0) return false
        if (d > 0 && col === grid.columns - 1) return true
        const s = pickable(n + d)
        if (!s.length) return true
        const mid = it => { const r = rowItem(it); return r ? r.mapToItem(flick.contentItem, 0, r.height / 2).y : 0 }
        const y = mid(store.index)
        let best = s[0]
        for (const i of s) if (Math.abs(mid(i) - y) < Math.abs(mid(best) - y)) best = i
        store.index = best
        return true
    }

    // The picked row in sight
    function reveal() {
        const i = store.index
        if (i < 0) return
        if (store.view !== "all") { list.positionViewAtIndex(i, ListView.Contain); return }
        const it = rowItem(i)
        if (!it) return
        const p = it.mapToItem(flick.contentItem, 0, 0)
        if (p.y < flick.contentY + 8) flick.contentY = Math.max(0, p.y - 8)
        else if (p.y + it.height > flick.contentY + flick.height - 8)
            flick.contentY = Math.min(flick.contentHeight - flick.height, p.y + it.height - flick.height + 8)
    }

    AppEmpty {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 40
        visible: root.store.rows.count === 0 && !root.store.loading
        c: root.c
        danger: root.store.error !== ""
        title: root.store.error ? "Can't read your day" : "Nothing to show"
        text: root.store.error ? root.store.error
            : "Today gathers Calendar, Tasks, Mail, Inbox and your Claude sessions: none of them is installed."
    }
}

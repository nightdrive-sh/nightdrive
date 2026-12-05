import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The review: the day's name and what it has over the list (AppPageHeader), Ask Claude and Settings at its right, then
// the whole day as a grid of cards (SectionCard), or one part's rows in a list (ItemRow).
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
            AppIconButton {
                visible: !root.navShown
                c: root.c; glyph: "panel-left"; tip: "Views"; keys: "Tab"; tipAlign: "right"
                onClicked: root.showNav()
            }
            AppButton {
                c: root.c; glyph: "sparkles"; label: root.narrow ? "" : "Ask Claude"
                tip: "A review of the day from Claude, in Ask Claude"; keys: "⇧C"
                onClicked: root.askClaude()
            }
            AppIconButton {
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

        // The whole day: a card per part, two columns where there is room, the cards of a row as high as each other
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

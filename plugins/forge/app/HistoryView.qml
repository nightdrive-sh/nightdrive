import QtQuick
import qs
import qs.kit

// History (#5441): every print there has been, the latest first, as `nightforge history --json` gives it (lib/printlog.py),
// a deleted model's too. Read while it shows, and again when the library or the printer changes. ⏎ opens the model's
// page, p prints it again (WindowKeys.onHistory).
Item {
    id: view
    required property QtObject c
    required property var app
    required property var store
    readonly property alias list: list

    property var rows: []
    property bool loaded: false
    property string error: ""
    property int index: 0
    readonly property var current: rows.length ? rows[Math.max(0, Math.min(rows.length - 1, index))] : null
    function pickAt(i) { index = Math.max(0, Math.min(rows.length - 1, i)) }

    property string text: ""            // the last answer: the same one again changes nothing, so a scrolled list stays
    function read() {
        if (reader.job) return
        reader.run(["history", "--json"], (d, error, t) => {
            view.error = error
            if (d && t !== view.text) {
                // The picked one stays picked as new ones come on top
                const was = view.current ? view.current.id + " " + view.current.at : ""
                view.text = t
                view.rows = d
                const i = d.findIndex(r => r.id + " " + r.at === was)
                view.index = i >= 0 ? i : Math.min(view.index, Math.max(0, d.length - 1))
            }
            if (!error) view.loaded = true
        })
    }
    onVisibleChanged: if (visible) read()
    Connections {
        target: view.store
        function onListTextChanged() { if (view.visible) view.read() }
        function onPrintingChanged() { if (view.visible) view.read() }
    }
    AppCli { id: reader; command: view.store.command; failure: view.store.failure }

    AppPageHeader {
        id: head
        width: parent.width
        c: view.c
        title: "History"
        subtitle: !view.loaded ? "" : view.rows.length === 1 ? "1 print" : view.rows.length + " prints"
    }
    ListView {
        id: list
        TouchScroll { view: list }
        anchors.top: head.bottom; anchors.topMargin: 8
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: view.c.pad; anchors.rightMargin: view.c.pad
        clip: true
        spacing: 2
        bottomMargin: 12
        model: view.rows
        currentIndex: view.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: HistoryRow {
            c: view.c; store: view.store
            selected: index === view.index
            active: !view.app.inSidebar
            onPicked: { view.app.inSidebar = false; view.index = index }
            onOpened: { view.app.inSidebar = false; view.index = index; view.app.openFromHistory(modelData) }
        }
    }
    AppEmpty {
        anchors.centerIn: parent
        c: view.c
        visible: view.error !== "" && !view.loaded || view.loaded && !view.rows.length
        danger: view.error !== "" && !view.loaded
        title: danger ? "" : "Nothing printed yet."
        text: danger ? view.store.clean(view.error) : "Each print shows here once it begins: when, how long it took and how it came out."
    }
}

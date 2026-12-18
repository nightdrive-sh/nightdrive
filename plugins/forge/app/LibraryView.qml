import QtQuick
import qs
import qs.kit

// The library: every print with its settings, the latest added first, a search over them and Add a model.
// Empty, it says how the first one comes.
Item {
    id: view
    required property QtObject c
    required property var app
    required property var store
    required property var actions
    required property var marks             // LibraryMarks
    required property var together          // Together.qml
    readonly property alias search: field
    readonly property alias list: list
    function printMarked() { together.start(printButton) }
    readonly property bool empty: store.loaded && store.prints.length === 0
    property bool claudeButton: false       // Claude can talk about the picked or marked ones, and isn't beside them (#5403)
    property bool asks: false
    signal toClaude()

    AppPageHeader {
        id: head
        width: parent.width
        c: view.c
        title: "Library"
        subtitle: !view.store.loaded ? "" : view.marks.count ? view.marks.count + " of " + view.store.prints.length + " marked"
                : view.store.query ? view.store.shown.length + " of " + view.store.prints.length
                : view.store.prints.length === 1 ? "1 print" : view.store.prints.length + " prints"
        AppButton {
            id: printButton
            visible: view.marks.count > 0
            c: view.c; large: true; strong: true
            glyph: "printer"; label: view.marks.count < 2 ? "Print" : view.width < 520 ? "Print " + view.marks.count : "Print " + view.marks.count + " together"
            tip: view.marks.count < 2 ? "With the same settings" : "On one plate: you see it first"; keys: "p"
            onClicked: view.printMarked()
        }
        AppButton {
            visible: !view.marks.count || view.width >= 520
            c: view.c; large: true; strong: view.empty
            glyph: "plus"; label: view.width < 420 ? "Add" : "Add a model"
            tip: "STL, 3MF, OBJ, STEP or a zip of them"; keys: "n"
            onClicked: view.actions.choose()
        }
        // Last: the window's corner, as in every app (#5131)
        ClaudeButton {
            c: view.c; visible: view.claudeButton; asks: view.asks
            tip: view.marks.count > 1 ? "Talk about the marked ones with Claude" : "Talk about it with Claude"
            onClicked: view.toClaude()
        }
    }
    AppSearchField {
        id: field
        visible: !view.empty
        anchors.top: head.bottom; anchors.topMargin: 10
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: view.c.pad + 16; anchors.rightMargin: view.c.pad + 16
        c: view.c
        reach: 4
        placeholder: "Search your prints"
        onEdited: view.store.search(text)
        // Cleared elsewhere too (Esc in the list, a model added): a binding on text would end at the first letter typed
        Connections { target: view.store; function onQueryChanged() { if (field.text !== view.store.query) field.text = view.store.query } }
        onReturnPressed: view.app.toList()
        onDownPressed: view.app.toList()
        onEscapePressed: { view.store.search(""); view.app.toList() }
    }
    ListView {
        id: list
        TouchScroll { view: list }
        // A plain click on the free space lets go of the marks (#4949)
        AppBlankTap { view: list; onBlank: view.marks.clear() }
        anchors.top: field.bottom; anchors.topMargin: 8
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: view.c.pad; anchors.rightMargin: view.c.pad
        clip: true
        spacing: 2
        bottomMargin: 12
        model: view.store.shown
        currentIndex: view.store.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: LibraryRow { c: view.c; app: view.app; store: view.store; marks: view.marks }
    }
    AppEmpty {
        anchors.centerIn: parent
        c: view.c
        visible: view.store.error !== "" && !view.store.loaded || view.empty || view.store.loaded && !view.store.shown.length
        danger: view.store.error !== "" && !view.store.loaded
        title: danger ? "" : view.empty ? "Nothing to print yet." : "No print by that name."
        text: danger ? view.store.clean(view.store.error)
            : view.empty ? "Drop a model here, or press n: an STL, 3MF, OBJ or STEP file, or the zip it came in. Or press t and make one from a template." : ""
    }
}

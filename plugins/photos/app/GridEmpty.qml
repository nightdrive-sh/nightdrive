import QtQuick
import qs
import qs.kit

// What the page says while it has no photos to show (#6228): that they are being read, for as long as it isn't known that
// there are none, and then that there are none, or why they can't be shown. Reading is said only after a moment, as most
// views come before it: a word gone as soon as it came would only flicker.
Item {
    id: root
    required property QtObject c
    required property var store
    required property var grid
    required property string view
    property string where: ""               // the library's folder, as the sidebar says it
    property int patience: 400              // ms until a wait is said

    // Said once, a view stays empty until photos come: with each change anywhere in the library it is read again.
    // Another view is never ready in the moment it is asked for, which ends it too
    property bool none: false
    readonly property bool bare: store.ready && !grid.count
    readonly property bool sure: bare && store.sure
    onSureChanged: if (sure) none = true
    onBareChanged: if (!bare) none = false

    // Another view on its way counts too: the photos still there are the last one's
    readonly property string wrong: store.wrong || store.trouble
    readonly property bool waiting: !store.ready || bare && !none && !wrong
    property bool shown: false              // the wait is said
    onWaitingChanged: if (!waiting) shown = false
    Timer {
        running: root.waiting && !root.shown
        interval: root.patience
        onTriggered: {
            root.shown = true
            if (!root.store.ready) root.grid.show([], 0, "")        // they would be taken for this view's
        }
    }

    Row {
        anchors.centerIn: parent
        visible: root.shown
        spacing: 8
        opacity: root.shown ? 1 : 0
        Behavior on opacity { enabled: root.shown; NumberAnimation { duration: 200 } }
        Spinner { c: root.c; running: root.shown; glyphSize: 15; anchors.verticalCenter: parent.verticalCenter }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: "Reading your photos…"
            color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.text
        }
    }
    AppEmpty {
        readonly property string wrong: root.wrong
        readonly property bool trash: root.view === root.store.trash
        anchors.centerIn: parent
        visible: root.bare && (wrong !== "" || root.none)
        c: root.c
        danger: wrong !== ""
        title: wrong ? "Photos can’t be shown" : trash ? "Trash is empty" : root.view === "Screenshots" ? "No screenshots"
             : root.view === "" ? "No photos yet" : "Nothing here yet"
        text: wrong ? wrong : trash ? "What you delete waits here for 30 days"
            : root.view === "Screenshots" ? "They come here as you take them"
            : root.view === "" ? "What you put in " + root.where + " shows here, by the day it was taken"
            : root.view === "Wallpapers" ? "Drop a photo on Wallpapers in the sidebar, and it is among the desktop’s backgrounds" : "Drag photos onto the folder in the sidebar"
    }
}

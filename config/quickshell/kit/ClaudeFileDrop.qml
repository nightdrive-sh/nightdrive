import QtQuick
import qs

// Files dragged anywhere over a Claude thread go with the message, any kind (#4172), as a paste does (ClaudePaste): a
// task's also become its attachments. The whole pane is the target, not only the field, and only it lights up (#4954:
// a task's page took every drop for the task's attachments, the field's own under it never reached). Without a place
// to keep them (`thread.pasteCli`, `pasteWhere`: Story's, a task page being left) the drop isn't the thread's, so it
// falls to whatever is under it. Text-only drags pass to the field's own DropArea (keys).
DropArea {
    id: drop
    objectName: "threadDrop"            // tests find it by name
    required property var thread
    required property var c
    keys: ["text/uri-list"]
    enabled: thread.takesDrops !== false
    // A drag from within the app (a QML Drag) carries no URLs, as its mimeData is only for a drag to another program:
    // an item that drags files here gives them as its dropUrls (Tasks' page_drop_test.py)
    function urls(d) {
        const own = Array.from(d.urls || [])
        return own.length ? own : Array.from((d.source && d.source.dropUrls) || [])
    }
    onEntered: d => {
        if (!thread.pasteCli || !thread.pasteWhere.length || !urls(d).some(u => u.toString().startsWith("file:///")))
            d.accepted = false
    }
    onDropped: d => {
        const paths = urls(d).map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, "")))
                            .filter(p => p.startsWith("/"))
        if (thread.takeFiles(paths)) d.acceptProposedAction()
    }
    // The pane's frame, as a task page's own drop shows it; the field's hint says what a drop does
    Rectangle {
        visible: drop.containsDrag
        anchors.fill: parent; anchors.margins: 4
        radius: 12
        color: Qt.rgba(drop.c.primary.r, drop.c.primary.g, drop.c.primary.b, 0.06)
        border.color: drop.c.primary; border.width: 2
    }
}

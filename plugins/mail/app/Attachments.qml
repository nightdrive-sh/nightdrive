import QtQuick
import qs
import qs.kit

// A message's attachments, as the last row of its header (Thread.qml), so they show as soon as the message opens
// instead of below a long text. A click on a chip saves it to the downloads folder, whatever the file (an HTML one
// opened in the browser, when it was wanted as a file, #4307); a double click opens it. The click waits out the double
// click's interval (saveLater), so a double click doesn't save it as well. A right click offers Open, Save to
// Downloads, Save to… and Save All to… (AttachmentMenu.qml). With two or more, "Save all" puts them all in the
// downloads folder.
// Dragged, one goes out as a file (AttachmentDrag.qml): onto a folder in Files, say. A newsletter's Unsubscribe comes
// last (Unsubscribe.qml). The chips wrap onto more lines in a narrow pane.
Flow {
    id: root
    required property QtObject c
    required property var app
    required property var msg           // the message: { id, files: [{ part, name, size }] … }
    property var unsubscribe: null      // its unsubscribe link (lib/unsubscribe.py), or null
    property var openLink: null         // Thread.openLink, which the Unsubscribe button's link goes through
    property var drag: null             // the window's AttachmentDrag, which a chip dragged out goes through
    property var menu: null             // the window's AttachmentMenu, which a right click opens
    spacing: 8
    // The link itself, not unsub.visible: a child's visible is false while its parent's is, so a newsletter with no
    // attachments never showed its button (#4111)
    visible: msg.files.length > 0 || !!unsubscribe
    Repeater {
        model: root.msg.files
        delegate: Rectangle {
            id: file
            required property var modelData
            implicitWidth: fileRow.implicitWidth + 28
            implicitHeight: 34
            radius: 8
            border.color: c.line
            color: fileHover.hovered ? c.hover : "transparent"
            HoverHandler { id: fileHover; cursorShape: Qt.PointingHandCursor }
            // TapHandler's singleTapped comes at once on the first tap, not after the double click's interval, so the
            // save waits on a timer of that length that a second tap stops
            TapHandler {
                onSingleTapped: saveLater.restart()
                onDoubleTapped: { saveLater.stop(); app.openPart(root.msg, file.modelData) }
            }
            Timer {
                id: saveLater
                interval: Qt.styleHints.mouseDoubleClickInterval
                onTriggered: app.savePart(root.msg, file.modelData)
            }
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: (point) => { if (root.menu) root.menu.show(file, point.position, root.msg, file.modelData) }
            }
            // Not over the right click's menu, which opens under the pointer
            Tip {
                y: parent.height + 10; c: root.c; text: "Click to save to Downloads, double-click to open"
                hovered: fileHover.hovered && !(root.menu && root.menu.shown)
            }
            // Pressed, the file is written out for a drag; dragged, it goes as a file. The chip's handler is deeper
            // than the header's (which drags the message out as text, OutDrag.qml), so it gets the drag first.
            PointHandler { onActiveChanged: if (active && root.drag) root.drag.prepare(root.msg, file.modelData) }
            DragHandler {
                target: null
                enabled: root.drag !== null
                grabPermissions: PointerHandler.TakeOverForbidden
                cursorShape: Qt.ClosedHandCursor
                onActiveChanged: active ? root.drag.start(file) : root.drag.release(file)
            }
            Row {
                id: fileRow
                anchors.centerIn: parent
                spacing: 10
                Text {
                    id: fileName
                    textFormat: Text.PlainText
                    text: file.modelData.name; color: c.text; font.family: c.font; font.pixelSize: Theme.size.small
                    // The chip stays inside a narrow pane: the name gives way to its size
                    width: Math.min(implicitWidth, 280, root.width - fileSize.implicitWidth - 38)
                    elide: Text.ElideMiddle
                }
                Text {
                    id: fileSize
                    text: app.size(file.modelData.size); color: c.faint; font.family: c.font; font.pixelSize: Theme.size.caption
                    anchors.baseline: fileName.baseline
                }
            }
        }
    }
    // Two or more: all of them to the downloads folder at once
    // The kit's bar button (#4102), as the reading bar's: it was a look of its own
    AppBarButton {
        visible: root.msg.files.length > 1
        c: root.c
        glyph: "download"; label: "Save all"; tip: "Save them all to Downloads"
        onClicked: app.saveAll(root.msg)
    }
    Unsubscribe { id: unsub; c: root.c; link: root.unsubscribe; open: root.openLink; narrow: root.width < 280 }
}

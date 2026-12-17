import QtQuick
import qs

// The message field's text in a view no higher than maxHeight (#4637): a long paste scrolls inside the field instead of
// growing it over the conversation and out of the pane. The TextEdit is its child, as wide as this; the caret stays in
// sight.
Flickable {
    id: flick
    required property TextEdit field
    property real maxHeight: 200
    height: Math.min(field.contentHeight, maxHeight)
    contentWidth: width
    contentHeight: field.contentHeight
    clip: contentHeight > height
    interactive: contentHeight > height
    boundsBehavior: Flickable.StopAtBounds
    acceptedButtons: Qt.NoButton        // a press and drag selects text
    TouchScroll { view: flick; enabled: flick.interactive }

    function follow() {
        const r = field.cursorRectangle
        const end = Math.max(0, contentHeight - height)
        if (r.y < contentY) contentY = Math.max(0, r.y)
        else if (r.y + r.height > contentY + height) contentY = Math.min(end, r.y + r.height - height)
        if (contentY > end) contentY = end      // text taken away (sent): no empty room under it
    }
    Connections {
        target: flick.field
        function onCursorRectangleChanged() { flick.follow() }
    }
    onHeightChanged: follow()
    onContentHeightChanged: follow()
}

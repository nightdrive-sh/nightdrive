import QtQuick
import qs
import qs.kit

// A feed on the Feeds page (FeedsPage.qml, #5457): its name, under it the site or address (what went wrong at its last
// fetch, when something did), and at the right how many new and how long since its newest story. A click opens its
// stories, as its sidebar row; Ctrl-click marks it, ⇧-click the rows from the picked one to it, as Recorder's and
// Files' rows; a right click its menu (Rename, Remove). Marked, it has the kit's checked bar.
AppRow {
    id: row
    required property var modelData
    required property int index
    required property var page              // FeedsPage: current, marks, open(), markTo(), toggleAt()
    readonly property var feed: modelData

    implicitHeight: 56
    selected: index === page.current
    active: page.activeFocus
    checked: page.marked[feed.id] === true
    TapHandler {
        acceptedModifiers: Qt.NoModifier
        onTapped: { row.page.current = row.index; row.page.open(row.index) }
    }
    // Not ⌘-click: ⌘ + a press is Hyprland's window drag. One handler for every modifier, as acceptedModifiers wants them
    // exact (Recorder's RecordingRow)
    TapHandler {
        acceptedModifiers: Qt.KeyboardModifierMask
        onTapped: {
            const m = point.modifiers
            if (m & Qt.ShiftModifier) row.page.markTo(row.index, (m & (Qt.ControlModifier | Qt.MetaModifier)) !== 0)
            else if (m & Qt.ControlModifier) row.page.toggleAt(row.index)
            else return
            row.page.current = row.index
        }
    }
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: p => { row.page.current = row.index; row.page.menu(row.index, row, p.position) }
    }

    Text {
        id: mark
        anchors.left: parent.left; anchors.leftMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g(row.checked ? "circle-check" : row.feed.error ? "circle-alert" : "rss")
        font.family: Icons.family; font.pixelSize: 16
        color: row.checked || row.selected ? row.c.accent : row.feed.error ? row.c.danger : row.c.dim
    }
    Column {
        anchors.left: mark.right; anchors.leftMargin: 12
        anchors.right: side.left; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: row.feed.title
            font.family: row.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            color: row.c.title
        }
        Text {
            width: parent.width
            elide: Text.ElideMiddle; textFormat: Text.PlainText
            text: row.feed.error ? "Didn't load: " + row.feed.error
                : (row.feed.site || row.feed.url).replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")
            font.family: row.c.font; font.pixelSize: Theme.size.body
            color: row.feed.error ? row.c.danger : row.checked ? Qt.lighter(row.c.dim, 1.3) : row.c.dim
        }
    }
    // New and the newest story's age, as a column: the counts line up down the page
    Column {
        id: side
        anchors.right: parent.right; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            anchors.right: parent.right
            text: row.feed.unread ? row.feed.unread + " new" : ""
            visible: text !== ""
            font.family: row.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: row.c.accent
        }
        Text {
            anchors.right: parent.right
            text: row.feed.newest ? row.page.app.ago(row.feed.newest) : "No stories"
            font.family: row.c.font; font.pixelSize: Theme.size.caption
            color: row.c.faint
        }
    }
}

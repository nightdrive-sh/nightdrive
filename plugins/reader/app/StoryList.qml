import QtQuick
import qs
import qs.kit

// The stories as a list, as Inbox's messages (its MessageList): a row each, the headline and how long ago over the feed
// and the start of its summary, an unread one with a dot and a brighter headline, its picture small at the right. The
// front page's other face (Front.qml's list): the same stories, the same keys, a click opens one as the cards do.
ListView {
    id: list
    required property QtObject c
    required property var app               // the window: feedName(), ago()
    property var stories: []
    property int current: 0                 // the keyboard's story, an index into stories (Front's, which moves it)
    property bool active: false             // the keys are here: the current row has the kit's frame
    signal open(int index)
    signal menu(int index, Item item, point pos)    // a right click on a row

    TouchScroll { view: list }
    clip: true
    spacing: 2
    boundsBehavior: Flickable.StopAtBounds
    model: stories
    currentIndex: current
    highlightFollowsCurrentItem: false
    onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
    // A page of rows for PgUp PgDn and ← →: as many as show
    readonly property int perPage: Math.max(1, Math.floor(height / 84))

    delegate: AppRow {
        id: row
        required property var modelData
        required property int index
        readonly property bool unread: !modelData.read
        readonly property var image: modelData.image || null
        width: ListView.view.width
        implicitHeight: Math.max(rowCol.implicitHeight + 32, image ? 82 : 0)
        c: list.c
        selected: index === list.current
        active: list.active
        TapHandler { onTapped: list.open(row.index) }
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: p => list.menu(row.index, row, p.position) }

        Column {
            id: rowCol
            anchors.left: parent.left; anchors.leftMargin: list.c.rowPad + list.c.dotPad     // the dot's column
            anchors.right: thumb.visible ? thumb.left : parent.right
            anchors.rightMargin: thumb.visible ? 16 : list.c.rowPad
            anchors.verticalCenter: parent.verticalCenter
            spacing: 7
            Item {
                width: parent.width; height: titleText.implicitHeight
                // Plain text: a headline is the feed's, which Qt would read as HTML if it held a tag
                Text {
                    id: titleText
                    textFormat: Text.PlainText
                    anchors.left: parent.left; anchors.right: dateText.left; anchors.rightMargin: 12
                    elide: Text.ElideRight
                    text: row.modelData.title || ""
                    font.family: list.c.font; font.pixelSize: Theme.size.text
                    font.weight: row.unread ? Theme.weight.demibold : Theme.weight.normal
                    color: row.selected || row.unread ? list.c.title : list.c.dim
                }
                Rectangle {
                    visible: row.unread
                    width: 6; height: 6; radius: 3
                    x: list.c.dotX; anchors.verticalCenter: titleText.verticalCenter
                    color: list.c.primary
                }
                Text {
                    id: dateText
                    anchors.right: parent.right; anchors.baseline: titleText.baseline
                    text: list.app.ago(row.modelData.published)
                    font.family: list.c.font; font.pixelSize: Theme.size.small
                    color: row.unread ? list.c.title : list.c.faint
                }
            }
            Text {
                width: parent.width
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: [list.app.feedName(row.modelData.feed), (row.modelData.summary || "").replace(/\s+/g, " ").trim()]
                      .filter(x => x).join("  ·  ")
                font.family: list.c.font; font.pixelSize: Theme.size.body; color: list.c.faint
            }
        }
        // Saved and Read later: the bookmark and the clock before the picture, as the cards show them
        Text {
            visible: !!row.modelData.saved || !!row.modelData.later
            anchors.right: thumb.visible ? thumb.left : parent.right
            anchors.rightMargin: thumb.visible ? 16 : list.c.rowPad
            anchors.top: parent.top; anchors.topMargin: 8
            text: [row.modelData.later ? Icons.g("clock") : "", row.modelData.saved ? Icons.g("bookmark") : ""].filter(x => x).join(" ")
            font.family: Icons.family; font.pixelSize: 12
            color: list.c.accent
        }
        Rectangle {
            id: thumb
            visible: !!row.image
            anchors.right: parent.right; anchors.rightMargin: list.c.rowPad
            anchors.verticalCenter: parent.verticalCenter
            width: 96; height: 58; radius: 6
            color: list.c.hover
            clip: true
            Image {
                anchors.fill: parent
                source: row.image ? "file://" + row.image.path : ""
                sourceSize.width: 192
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                opacity: row.modelData.read ? 0.6 : 1
            }
        }
    }
}

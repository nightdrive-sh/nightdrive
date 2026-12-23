import QtQuick
import qs
import qs.kit

// Now playing, over the whole window: the cover large, the player, what the episode is about, and what comes after it.
// Wide, the cover is beside the rest; in a narrow window over it.
Rectangle {
    id: root
    required property QtObject c
    required property var win
    property bool open: false
    readonly property var player: win.player
    readonly property var episode: player.episode
    readonly property bool wide: width >= 760
    property real up: open ? 1 : 0
    Behavior on up { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
    visible: up > 0
    width: parent.width; height: parent.height
    y: (1 - up) * height
    color: c.solid
    onEpisodeChanged: if (!episode) win.nowOpen = false
    PressGuard {}
    MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: w => w.accepted = true }

    AppHeaderButton { x: 12; y: 12; z: 1; c: root.c; glyph: "chevron-down"; tip: "Close"; keys: "Esc"; onClicked: root.win.nowOpen = false }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter; y: 21
        textFormat: Text.PlainText
        text: root.player.elsewhere ? "Playing on " + root.player.elsewhere : "Now playing"
        font.family: root.c.font; font.pixelSize: Theme.size.body
        color: root.player.elsewhere ? root.c.ok : root.c.dim
    }
    AppHeaderButton {
        id: more
        anchors.right: parent.right; anchors.rightMargin: 12; y: 12; z: 1
        c: root.c; glyph: "ellipsis"; tip: "More"; keys: "m"; tipAlign: "right"
        onClicked: root.win.menu.episode(root.episode, more, Qt.point(0, more.height + 4))
    }
    Flickable {
        id: view
        TouchScroll { view: view }
        anchors.fill: parent; anchors.topMargin: 60
        clip: true
        contentHeight: Math.max(height, body.y + body.height + 40)
        Item {
            id: body
            readonly property real side: root.wide ? Math.min(400, root.width * 0.4, view.height - 60) : Math.min(330, root.width * 0.72, view.height * 0.5)
            width: root.wide ? side + 56 + words.width : words.width
            height: root.wide ? Math.max(side, words.height) : side + 26 + words.height
            x: (view.width - width) / 2
            y: root.wide ? Math.max(0, (view.height - height) / 2 - 20) : 10
            Cover {
                id: art
                x: root.wide ? 0 : (body.width - width) / 2
                y: root.wide ? (body.height - height) / 2 : 0
                c: root.c; covers: root.win.covers; url: root.episode ? root.episode.image : ""
                size: body.side
            }
            Column {
                id: words
                x: root.wide ? body.side + 56 : 0
                y: root.wide ? (body.height - height) / 2 : body.side + 26
                width: Math.min(420, root.width - (root.wide ? body.side + 56 + 80 : 40))
                Text {
                    width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: root.episode ? root.episode.title : ""
                    font.family: root.c.font; font.pixelSize: Theme.size.titleCompact; font.weight: Theme.weight.demibold; font.letterSpacing: -0.3
                    color: root.c.title
                }
                Item { width: 1; height: 5 }
                Elsewhere { width: parent.width; c: root.c; player: root.player; link: true; onClicked: root.win.openPodcastOf(root.episode) }
                Item { width: 1; height: 20 }
                SeekBar { width: parent.width; c: root.c; player: root.player }
                Item { width: 1; height: 14 }
                Controls { anchors.horizontalCenter: parent.horizontalCenter; c: root.c; win: root.win; size: 36; filled: true }
                Item { width: 1; height: 22 }
                Text {
                    visible: text !== ""
                    width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    maximumLineCount: 6; elide: Text.ElideRight
                    lineHeight: 1.35
                    text: root.episode ? root.episode.about : ""
                    font.family: root.c.font; font.pixelSize: Theme.size.text
                    color: root.c.text
                }
                Text {
                    visible: next.count > 0
                    topPadding: 24; bottomPadding: 6
                    textFormat: Text.PlainText
                    text: "Up Next"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: root.c.dim
                }
                Repeater {
                    id: next
                    model: root.win.store.queue.slice(0, 3)
                    delegate: EpisodeRow {
                        id: row
                        required property var modelData
                        x: -root.c.rowPad
                        width: words.width + 2 * root.c.rowPad
                        c: root.c; win: root.win
                        episode: modelData
                        small: true
                        onOpened: root.win.openRow(modelData)
                        onMenuAsked: (item, at) => root.win.menu.episode(modelData, item, at)
                    }
                }
            }
        }
    }
}

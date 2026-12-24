import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// An episode in a list: its podcast's cover (not on the podcast's own page), its title, how long it is or what is left,
// and what can be done to it, which comes up under the pointer or the keys. In Up Next a grip at its left drags it.
AppRow {
    id: root
    required property var episode
    required property var win
    property bool cover: true               // the podcast's cover and name; without, the day
    property bool grip: false
    property bool small: false              // Now playing's Up Next: the picture smaller, no room for more
    readonly property var player: win.player
    readonly property bool narrow: width < 480
    readonly property bool current: !!win.store.now && win.store.now.id === episode.id
    readonly property bool on: player.plays(episode)
    readonly property real at: player.placeOf(episode)
    readonly property real secs: player.secsOf(episode)
    readonly property bool heard: episode.played && !(at > 0)
    readonly property string file: win.downloads.state(episode.id)
    signal opened()
    signal menuAsked(Item item, point at)
    signal gripped(real sceneY)             // dragged by the grip: where the pointer is; then dropped
    signal dropped()
    height: small ? 56 : 66

    component Act: AppIconButton { c: root.c; implicitWidth: 30; implicitHeight: 30; glyphSize: 16; tipAlign: "right" }

    // The grip's dots, in Up Next
    Text {
        id: dots
        visible: root.grip
        x: 6; width: 16
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: Icons.g("grip-vertical"); font.family: Icons.family; font.pixelSize: 16
        color: hold.hovered || drag.active ? root.c.text : root.c.faint
        Item {
            anchors.centerIn: parent
            width: 30; height: root.height
            HoverHandler { id: hold; cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor }
            DragHandler {
                id: drag
                target: null
                xAxis.enabled: false
                onActiveChanged: if (!active) root.dropped()
                onCentroidChanged: if (active) root.gripped(centroid.scenePosition.y)
            }
        }
    }
    Item {
        id: main
        x: root.grip ? 28 : root.c.rowPad
        width: tools.x - x - 8
        height: parent.height
        TapHandler { acceptedModifiers: Qt.NoModifier; onTapped: root.opened() }
        Cover {
            id: art
            visible: root.cover
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; covers: root.win.covers; url: root.episode.image; size: root.small ? 40 : 48
            opacity: root.heard ? 0.55 : 1
        }
        Column {
            anchors.left: art.visible ? art.right : parent.left; anchors.leftMargin: art.visible ? 14 : 0
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Text {
                width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                text: root.episode.title
                font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                color: root.current ? root.c.accent : root.heard ? root.c.dim : root.c.title
            }
            Row {
                width: parent.width
                spacing: 6
                Text {
                    id: here
                    visible: root.file !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: Icons.g("arrow-down-to-line"); font.family: Icons.family; font.pixelSize: 12
                    color: root.file === "here" ? root.c.ok : root.c.dim
                    opacity: root.file === "waiting" ? 0.5 : 1
                }
                Text {
                    width: parent.width - (here.visible ? here.width + parent.spacing : 0)
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    readonly property string rest: Words.left(root.episode, root.at, root.secs)
                    readonly property string came: root.file !== "coming" ? "" : root.win.downloads.part > 0 ? Math.round(root.win.downloads.part * 100) + " %" : "Downloading"
                    // Narrow, the time goes first: the podcast's name is what may be cut
                    text: [came].concat(!root.cover ? [Words.day(root.episode.published, Regional.now, Regional.format), rest]
                                        : root.narrow ? [rest, root.episode.podcast] : [root.episode.podcast, rest]).filter(w => w).join(" · ")
                    font.family: root.c.font; font.pixelSize: Theme.size.body
                    font.features: { "tnum": 1 }
                    color: root.c.dim
                }
            }
            Item {
                visible: root.at > 0 && root.secs > 0
                width: 1; height: 6
                AppProgress { y: 3; width: Math.min(180, main.width - 80); height: 3; c: root.c; value: root.at / root.secs }
            }
        }
    }
    Row {
        id: tools
        anchors.right: parent.right; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        readonly property bool up: root.hovered || root.selected || root.narrow
        Act {
            visible: !root.narrow || root.grip
            opacity: tools.up ? 1 : 0
            glyph: root.grip ? "x" : root.episode.queued ? "check" : "list-plus"
            tip: root.grip ? "Remove from Up Next" : root.episode.queued ? "In Up Next: take it away" : "Add to Up Next"
            keys: root.grip ? "d" : "q"
            onClicked: root.win.acts.toggleQueued([root.episode])
        }
        Act {
            id: more
            visible: !root.narrow || !root.grip
            opacity: tools.up ? 1 : 0
            glyph: "ellipsis"; tip: "More"; keys: "m"
            onClicked: root.menuAsked(more, Qt.point(0, more.height + 4))
        }
        Item { width: 6; height: 1 }
        PlayButton {
            c: root.c
            on: root.on
            loading: root.on && root.player.loading
            onClicked: root.win.acts.play(root.episode)
        }
    }
    AppRightTap { onTapped: p => root.menuAsked(root, p.position) }
}

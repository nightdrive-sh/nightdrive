import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// An episode's page: its cover and title, play, Up Next and download, and what it is about
Flickable {
    id: root
    required property QtObject c
    required property var win
    required property var episode           // the row as it is now (Shell keeps it up to date)
    property real indent: 0
    readonly property var player: win.player
    readonly property bool on: player.plays(episode)
    readonly property real place: player.placeOf(episode)
    readonly property string file: win.downloads.state(episode.id)
    readonly property bool narrow: width < 520
    TouchScroll { view: root }
    clip: true
    contentHeight: column.height + 40
    Column {
        id: column
        x: root.indent
        width: Math.min(700, root.width - 2 * root.indent)
        spacing: 20
        Item {
            width: parent.width
            height: Math.max(art.height, words.height)
            Cover {
                id: art
                c: root.c; covers: root.win.covers; url: root.episode.image
                size: root.narrow ? 84 : 120
            }
            Column {
                id: words
                anchors.left: art.right; anchors.leftMargin: root.narrow ? 16 : 24
                anchors.right: parent.right
                anchors.verticalCenter: art.verticalCenter
                spacing: 4
                Text {
                    width: Math.min(implicitWidth, parent.width); elide: Text.ElideRight; textFormat: Text.PlainText
                    text: root.episode.podcast
                    font.family: root.c.font; font.pixelSize: Theme.size.body
                    font.underline: over.hovered
                    color: root.c.accent
                    HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: root.win.openPodcastOf(root.episode) }
                }
                Text {
                    width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: root.episode.title
                    font.family: root.c.font; font.pixelSize: root.narrow ? Theme.size.heading : root.c.titleSize; font.weight: Theme.weight.demibold; font.letterSpacing: -0.4
                    color: root.c.title
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: [Words.day(root.episode.published, Regional.now, Regional.format),
                           Words.left(root.episode, root.place, root.player.secsOf(root.episode))].filter(w => w).join(" · ")
                    font.family: root.c.font; font.pixelSize: Theme.size.body
                    color: root.c.dim
                }
            }
        }
        Flow {
            width: parent.width
            spacing: 8
            AppButton {
                c: root.c; large: true; strong: true
                glyph: root.on ? "pause" : "play"
                label: root.on ? "Pause" : root.place > 0 ? "Continue at " + Words.clock(root.place) : "Play"
                tip: root.on ? "Pause" : "Play"; keys: "p"; tipAlign: "left"
                onClicked: root.win.acts.play(root.episode)
            }
            AppButton {
                c: root.c; large: true
                glyph: root.episode.queued ? "check" : "list-plus"
                label: root.episode.queued ? "In Up Next" : "Up Next"
                tip: root.episode.queued ? "Remove from Up Next" : "Add to Up Next"; keys: "q"; tipAlign: "left"
                onClicked: root.win.acts.toggleQueued([root.episode])
            }
            AppButton {
                c: root.c; large: true
                glyph: root.file === "here" ? "check" : "arrow-down-to-line"
                label: root.file === "here" ? "Downloaded" : root.file === "waiting" ? "Waiting"
                     : root.file === "coming" ? (root.win.downloads.part > 0 ? Math.round(root.win.downloads.part * 100) + " %" : "Downloading") : "Download"
                tip: root.file === "here" ? "Remove the download" : root.file ? "Stop" : "Keep it on this computer"; keys: "w"; tipAlign: "left"
                onClicked: root.win.acts.download(root.episode)
            }
            AppButton {
                id: more
                c: root.c; large: true
                glyph: "ellipsis"; tip: "More"; keys: "m"
                onClicked: root.win.menu.episode(root.episode, more, Qt.point(0, more.height + 4))
            }
        }
        AppText {
            width: Math.min(620, parent.width)
            c: root.c
            content: root.episode.about || ""
            links: true
            lineHeight: 1.35
            wrapMode: Text.Wrap
            color: root.c.body
            font.family: root.c.font; font.pixelSize: Theme.size.text
            onLinkActivated: link => Qt.openUrlExternally(link)
        }
    }
}

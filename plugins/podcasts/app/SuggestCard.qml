import QtQuick
import qs
import qs.kit
import "Words.js" as Words

// A podcast Claude suggests: what it is, why this one, and its newest episode to hear before subscribing
Rectangle {
    id: root
    required property QtObject c
    required property var win
    required property var podcast
    property bool selected: false
    property bool active: false
    signal picked()
    readonly property var newest: podcast.newest
    readonly property var player: win.player
    readonly property real pad: 16
    implicitHeight: all.height + 2 * pad
    radius: 12
    color: c.raised
    border.color: selected ? active ? c.primary : c.line : "transparent"

    component Line: Text { width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight; font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim }

    Column {
        id: all
        x: root.pad; y: root.pad
        width: parent.width - 2 * root.pad
        spacing: 14
        Item {
            width: parent.width; height: Math.max(art.height, words.height)
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { root.picked(); root.win.openPodcast(root.podcast) } }
            Cover { id: art; c: root.c; covers: root.win.covers; url: root.podcast.image; size: root.width < 460 ? 64 : 92 }
            Column {
                id: words
                anchors.left: art.right; anchors.leftMargin: 16; anchors.right: parent.right
                spacing: 3
                Line { text: root.podcast.title; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold; color: root.c.title }
                Line { text: [root.podcast.author, root.podcast.genre].filter(w => w).join(" · ") }
                Line {
                    topPadding: 3
                    visible: text !== ""
                    wrapMode: Text.Wrap; maximumLineCount: 3; lineHeight: 1.25
                    text: (root.podcast.about || "").replace(/\s+/g, " ")
                    color: root.c.text
                }
            }
        }
        Item {
            visible: root.podcast.why !== ""
            width: parent.width; height: why.height
            Text { y: 1; textFormat: Text.PlainText; text: Icons.g("sparkles"); font.family: Icons.family; font.pixelSize: 14; color: root.c.accent }
            Line { id: why; x: 24; width: parent.width - x; wrapMode: Text.Wrap; maximumLineCount: 4; lineHeight: 1.25; text: root.podcast.why; color: root.c.text }
        }
        Item {
            width: parent.width; height: 38
            PlayButton {
                id: play
                anchors.verticalCenter: parent.verticalCenter
                c: root.c
                on: root.player.plays(root.newest)
                loading: on && root.player.loading
                onClicked: { root.picked(); root.win.acts.play(root.newest) }
            }
            Column {
                anchors.left: play.right; anchors.leftMargin: 12; anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 1
                Line {
                    text: ["Newest", Words.day(root.newest.published, Regional.now, Regional.format),
                           Words.left(root.newest, root.player.placeOf(root.newest), root.player.secsOf(root.newest))].filter(w => w).join(" · ")
                    font.pixelSize: Theme.size.caption
                }
                Line { text: root.newest.title; color: root.player.plays(root.newest) ? root.c.accent : root.c.title }
            }
        }
        Flow {
            width: parent.width
            spacing: 8
            AppButton {
                c: root.c; large: true     // a page's size, as on the podcast's own page and the other apps' (#5896)
                strong: !root.podcast.subscribed
                glyph: root.podcast.subscribed ? "check" : "plus"
                label: root.podcast.subscribed ? "Subscribed" : "Subscribe"
                tip: root.podcast.subscribed ? "Unsubscribe" : ""
                tipAlign: "left"
                onClicked: { root.picked(); root.win.acts.subscribe(root.podcast) }
            }
            AppButton { c: root.c; large: true; quiet: true; label: "All episodes"; onClicked: { root.picked(); root.win.openPodcast(root.podcast) } }
        }
    }
}

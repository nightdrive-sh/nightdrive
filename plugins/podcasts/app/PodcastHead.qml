import QtQuick
import qs
import qs.kit

// The top of a podcast's page: its cover, its name, who makes it and what it is about, with Subscribe and Play
Item {
    id: root
    required property QtObject c
    required property var win
    required property var podcast
    property real indent: 0
    property bool failed: false             // its episodes didn't come
    readonly property bool narrow: width < 520
    // The one Play begins: half heard, else the newest not heard
    readonly property var items: win.store.page ? win.store.page.items : []
    readonly property var next: items.find(e => win.player.placeOf(e) > 0 && !e.played) || items.find(e => !e.played) || items[0] || null
    readonly property bool on: win.player.plays(next)
    implicitHeight: Math.max(art.height, words.height) + 26 + label.height
    Cover {
        id: art
        x: root.indent
        c: root.c; covers: root.win.covers; url: root.podcast.image
        size: root.narrow ? 104 : root.c.compact ? 140 : 190
    }
    Column {
        id: words
        anchors.left: art.right; anchors.leftMargin: root.narrow ? 16 : 26
        anchors.right: parent.right; anchors.rightMargin: root.indent
        Text {
            width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; textFormat: Text.PlainText
            text: root.podcast.title
            font.family: root.c.font; font.pixelSize: root.narrow ? Theme.size.display : root.c.titleSize; font.weight: Theme.weight.demibold; font.letterSpacing: -0.4
            color: root.c.title
        }
        Text {
            visible: text !== ""
            topPadding: 3
            width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
            text: root.podcast.author || ""
            font.family: root.c.font; font.pixelSize: Theme.size.body
            color: root.c.dim
        }
        Text {
            visible: text !== ""
            topPadding: 12
            width: Math.min(560, parent.width); wrapMode: Text.Wrap; textFormat: Text.PlainText
            maximumLineCount: root.narrow ? 4 : 5; elide: Text.ElideRight
            lineHeight: 1.3
            text: (root.podcast.about || "").replace(/\s+/g, " ")
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.text
        }
        AppNote {
            width: Math.min(560, parent.width)
            c: root.c; closable: false; tone: root.c.warning
            text: root.podcast.error ? "Its feed can’t be read: " + root.podcast.error : ""
        }
        Item { width: 1; height: 16 }
        Flow {
            width: parent.width
            spacing: 8
            AppButton {
                c: root.c; large: true
                visible: !!root.podcast.subscribed || !!root.podcast.feed
                strong: !root.podcast.subscribed
                glyph: root.podcast.subscribed ? "check" : "plus"
                label: root.podcast.subscribed ? "Subscribed" : "Subscribe"
                tip: root.podcast.subscribed ? "Unsubscribe" : ""
                tipAlign: "left"
                onClicked: root.win.acts.subscribe(root.podcast)
            }
            AppButton {
                visible: root.next !== null
                c: root.c; large: true
                glyph: root.on ? "pause" : "play"
                label: root.on ? "Pause" : root.win.player.placeOf(root.next) > 0 ? "Continue" : "Play the newest"
                onClicked: root.win.acts.play(root.next)
            }
        }
    }
    Text {
        id: label
        anchors.bottom: parent.bottom
        x: root.indent; height: 30
        verticalAlignment: Text.AlignBottom; bottomPadding: 6
        textFormat: Text.PlainText
        text: root.win.store.page ? "Episodes" : root.failed ? "Its episodes can’t be shown now" : root.podcast.title ? "Getting its episodes…" : ""
        font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: root.c.dim
    }
}

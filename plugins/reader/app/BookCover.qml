import QtQuick
import qs

// A book's or a magazine's cover on the shelf (Library.qml): its own picture, or, for a book without one, a plain cover
// set in the headline face (the title, a rule, the author), in a tone from the title so a shelf of them isn't all alike.
Item {
    id: cover
    required property QtObject c
    required property QtObject t
    property var book: ({})
    property bool current: false

    readonly property bool hasImage: !!(book.cover && book.cover.path)
    // A tone of its own: the title's letters added up, on the theme's dark ground
    readonly property real hue: {
        let n = 0
        const s = book.title || ""
        for (let i = 0; i < s.length; i++) n = (n * 31 + s.charCodeAt(i)) % 360
        return n / 360
    }

    // A shadow, as of a book standing a little out from the shelf
    Rectangle {
        x: 4; y: 6; width: parent.width; height: parent.height; radius: 3
        color: "#000000"; opacity: 0.35
    }
    Rectangle {
        anchors.fill: parent
        radius: 3
        clip: true
        color: cover.hasImage ? c.solid : Qt.hsla(cover.hue, 0.32, 0.22, 1)
        Image {
            anchors.fill: parent
            visible: cover.hasImage
            source: cover.hasImage ? "file://" + cover.book.cover.path : ""
            sourceSize.height: Math.round(cover.height * 1.5)
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
        }
        Column {
            visible: !cover.hasImage
            x: 14; y: Math.round(parent.height * 0.16)
            width: parent.width - 28
            spacing: 12
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                textFormat: Text.PlainText
                wrapMode: Text.WordWrap
                maximumLineCount: 5
                elide: Text.ElideRight
                text: cover.book.title || ""
                font.family: cover.t.display; font.weight: Font.Medium; font.pixelSize: Math.max(15, Math.round(cover.width / 8))
                lineHeight: 1.05
                color: Qt.hsla(cover.hue, 0.5, 0.9, 1)
            }
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: 28; height: 1; color: Qt.hsla(cover.hue, 0.5, 0.75, 1) }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: (cover.book.author || "").toUpperCase()
                font.family: cover.c.font; font.pixelSize: Theme.size.caption; font.letterSpacing: 1.2
                color: Qt.hsla(cover.hue, 0.4, 0.8, 1)
            }
        }
    }
    // The keyboard's choice
    Rectangle {
        anchors.fill: parent; anchors.margins: -5
        radius: 6
        color: "transparent"
        border.width: 2; border.color: c.primary
        visible: cover.current
    }
}

import QtQuick
import qs
import "ClaudeItems.js" as Items

// What an app's Claude conversation added, a card in its thread at the reply where it happened (#5469): a print in
// Forge, later a note, an event, a task. The same in every app (ClaudeThread draws it from the line, ClaudeItems.js);
// the app gives only how its things look, itemLook(ref) => {name, facts: [..] or a line, picture: a path, glyph}, null
// once it no longer has the thing, and what a click does (openItem). Without an itemLook it is the line's title alone.
// Quiet as Tasks' task card (AddedCard): a tint of the primary, a picture or the thing's glyph, its name and a line of
// facts, a chevron while it opens.
Rectangle {
    id: card
    required property var c
    required property var item              // {ref, title}: ClaudeItems.items
    property var itemLook: null             // the thread's (ClaudeThread.itemLook)
    property string glyph: "package"        // when the look gives none
    signal opened(string ref)

    // Called here, in the binding, so what the app's look reads (its list of things) makes the card follow it: a
    // picture drawn later, a rename, the thing gone
    readonly property var look: itemLook ? itemLook(item.ref) : undefined
    readonly property var shown: Items.shown(item, look, glyph)

    width: parent ? Math.min(parent.width, 460) : 460
    implicitHeight: 64
    height: implicitHeight
    radius: 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered && shown.opens ? 0.12 : 0.06)

    HoverHandler { id: hover; cursorShape: card.shown.opens ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler { onTapped: if (card.shown.opens) card.opened(card.item.ref) }

    Rectangle {
        id: thumb
        x: 8; anchors.verticalCenter: parent.verticalCenter
        width: 48; height: 48; radius: 8
        color: card.c.raised
        Image {
            id: image
            anchors.fill: parent; anchors.margins: 4
            source: card.shown.picture
            sourceSize: Qt.size(128, 128)       // a model's 512 px drawn small would shimmer and take the memory
            fillMode: Image.PreserveAspectFit; asynchronous: true; mipmap: true
        }
        Text {
            textFormat: Text.PlainText
            visible: image.status !== Image.Ready && image.status !== Image.Loading
            anchors.centerIn: parent
            text: Icons.g(card.shown.glyph)
            font.family: Icons.familyLight; font.pixelSize: 20
            color: card.shown.gone ? card.c.faint : card.c.accent
        }
    }
    Column {
        anchors.left: thumb.right; anchors.leftMargin: 12
        anchors.right: chevron.left; anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: card.shown.name
            font.family: card.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            font.strikeout: card.shown.gone
            color: card.shown.gone ? card.c.dim : card.c.title
        }
        Text {
            width: parent.width
            visible: text !== ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: card.shown.facts
            font.family: card.c.font; font.pixelSize: Theme.size.body
            color: card.shown.gone ? card.c.faint : card.c.dim
        }
    }
    Text {
        id: chevron
        textFormat: Text.PlainText
        anchors.right: parent.right; anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        visible: card.shown.opens
        width: visible ? implicitWidth : 0
        text: Icons.g("chevron-right")
        font.family: Icons.familyLight; font.pixelSize: 16
        color: hover.hovered ? card.c.title : card.c.faint
    }
}

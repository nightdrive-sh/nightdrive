import QtQuick
import qs
import "ClaudeItems.js" as Items

// What an app's Claude conversation added, a card in its thread at the reply where it happened (#5469): a print in
// Forge, a task in Tasks (#5470), later a note, an event. The same in every app (ClaudeThread draws it from the line,
// ClaudeItems.js); the app gives only how its things look, itemLook(ref) => {name, facts: [..] or a line, picture: a
// path, glyph, struck}, null once it no longer has the thing, and what a click does (openItem). Without an itemLook it
// is the line's title alone. A tint of the primary, a picture or the thing's glyph, its name and a line of facts, a
// chevron while it opens.
// An app that draws the card itself (Tasks' AddedCard) may give it buttons of its own before the chevron (trailing),
// another mark there (a fold's chevron-down), and compact: a row of a list, its facts beside the name.
Rectangle {
    id: card
    required property var c
    required property var item              // {ref, title}: ClaudeItems.items
    property var itemLook: null             // the thread's (ClaudeThread.itemLook)
    property string glyph: "package"        // when the look gives none
    property bool compact: false
    property string mark: "chevron-right"   // at its end while it opens
    property alias trailing: buttons.data   // the app's own buttons (AppButton), before the mark
    readonly property alias hovered: hover.hovered
    signal opened(string ref)

    // Called here, in the binding, so what the app's look reads (its list of things) makes the card follow it: a
    // picture drawn later, a rename, the thing gone
    readonly property var look: itemLook ? itemLook(item.ref) : undefined
    readonly property var shown: Items.shown(item, look, glyph)

    width: parent ? Math.min(parent.width, 460) : 460
    implicitHeight: compact ? 36 : 64
    height: implicitHeight
    radius: compact ? 8 : 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered && shown.opens ? 0.12 : 0.06)

    HoverHandler { id: hover; cursorShape: card.shown.opens ? Qt.PointingHandCursor : Qt.ArrowCursor }
    // Not a tap on one of the app's buttons: theirs only takes a passive grab, so this one would fire too (Tasks' Do task
    // opened the task it should start without opening, Undo folded the list, #5470)
    TapHandler {
        onTapped: point => {
            if (buttons.width > 0 && buttons.contains(buttons.mapFromItem(card, point.position))) return
            if (card.shown.opens) card.opened(card.item.ref)
        }
    }

    Rectangle {
        id: thumb
        x: card.compact ? 6 : 8; anchors.verticalCenter: parent.verticalCenter
        width: card.compact ? 26 : 48; height: width; radius: card.compact ? 6 : 8
        color: card.c.raised
        Image {
            id: image
            anchors.fill: parent; anchors.margins: card.compact ? 2 : 4
            source: card.shown.picture
            sourceSize: Qt.size(128, 128)       // a model's 512 px drawn small would shimmer and take the memory
            fillMode: Image.PreserveAspectFit; asynchronous: true; mipmap: true
        }
        Text {
            textFormat: Text.PlainText
            visible: image.status !== Image.Ready && image.status !== Image.Loading
            anchors.centerIn: parent
            text: Icons.g(card.shown.glyph)
            font.family: Icons.familyLight; font.pixelSize: card.compact ? 14 : 20
            color: card.shown.struck ? card.c.faint : card.c.accent
        }
    }
    // Its name over its facts; compact, the facts after the name on its line, the name giving way first
    Item {
        id: words
        anchors.left: thumb.right; anchors.leftMargin: card.compact ? 10 : 12
        anchors.right: buttons.left; anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        height: card.compact ? name.implicitHeight : name.implicitHeight + 3 + (facts.visible ? facts.implicitHeight : 0)
        Text {
            id: name
            width: card.compact ? Math.min(implicitWidth, Math.max(0, words.width - (facts.visible ? facts.implicitWidth + 10 : 0)))
                                : words.width
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: card.shown.name
            font.family: card.c.font; font.pixelSize: card.compact ? Theme.size.body : Theme.size.text
            font.weight: card.compact ? Theme.weight.normal : Theme.weight.medium
            font.strikeout: card.shown.struck
            color: card.shown.struck ? card.c.dim : card.compact ? card.c.text : card.c.title
        }
        Text {
            id: facts
            x: card.compact ? name.width + 10 : 0
            y: card.compact ? (name.implicitHeight - implicitHeight) / 2 : name.implicitHeight + 3
            width: card.compact ? Math.min(implicitWidth, words.width - x) : words.width
            visible: text !== ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: card.shown.facts
            font.family: card.c.font; font.pixelSize: card.compact ? Theme.size.caption : Theme.size.body
            color: card.shown.gone || card.compact ? card.c.faint : card.c.dim
        }
    }
    Row {
        id: buttons
        anchors.right: chevron.left; anchors.rightMargin: chevron.visible ? 4 : 0
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2
    }
    Text {
        id: chevron
        textFormat: Text.PlainText
        anchors.right: parent.right; anchors.rightMargin: card.compact ? 10 : 12
        anchors.verticalCenter: parent.verticalCenter
        visible: card.shown.opens && card.mark !== ""
        // A fixed width: a Text's own implicitWidth here looped through the glyph's font
        width: visible ? font.pixelSize + 2 : 0
        horizontalAlignment: Text.AlignHCenter
        text: Icons.g(card.mark)
        font.family: Icons.familyLight; font.pixelSize: card.compact ? 14 : 16
        color: hover.hovered ? card.c.title : card.c.faint
    }
}

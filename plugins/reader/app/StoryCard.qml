import QtQuick
import qs

// A story on the front page, in its slot's style (FrontLayout.js): cover (the picture fills the slot, the headline over
// it), side (the picture on the left half), top (the picture above) or text (a headline in big type and the excerpt).
// The headline takes the biggest size that fits (Text.Fit), so a short one stands large and a long one still fits.
Rectangle {
    id: card
    required property QtObject c
    required property QtObject t
    required property var app               // the window: feedName(), ago()
    property var story: ({})
    property string kind: "text"            // cover, side, top, text
    property int cells: 1                   // the slot's area in cells
    property bool tall: false
    property bool current: false            // the keyboard's story (a frame while the keys are in use)
    signal open()
    signal menu(point pos)                  // a right click, at pos in the card

    readonly property bool hasImage: kind !== "text" && !!story.image
    readonly property int pad: cells >= 4 ? 26 : 18
    readonly property int headMax: kind === "cover" ? (cells >= 6 ? 50 : cells >= 4 ? 40 : 30)
                                 : kind === "text" ? (cells >= 4 ? 42 : cells >= 2 ? 31 : 23)
                                 : kind === "side" ? 25 : (tall ? 25 : 21)
    color: hover.hovered ? Qt.rgba(1, 1, 1, 0.065) : Qt.rgba(1, 1, 1, 0.035)
    // Read (#5439): it keeps its place, its picture and headline a little dimmer, as the list's read row (#5406), and a
    // green check at its top right corner
    readonly property bool read: !!story.read
    clip: true
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: card.open() }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: p => card.menu(p.position) }

    // The picture: the whole card (cover), its left half (side) or its top (top)
    Image {
        id: pic
        visible: card.hasImage
        x: 0; y: 0
        width: card.kind === "side" ? Math.round(card.width / 2) : card.width
        height: card.kind === "cover" ? card.height : card.kind === "side" ? card.height
              : Math.round(card.height * (card.tall ? 0.42 : 0.52))
        source: card.hasImage ? "file://" + card.story.image.path : ""
        sourceSize.width: Math.min(1600, Math.round(width * 1.6))
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        opacity: status !== Image.Ready ? 0 : card.read ? 0.6 : 1
        Behavior on opacity { NumberAnimation { duration: 180 } }
    }
    // Over a cover: dark from the bottom, so a white headline reads on any picture. A light one (a white app's
    // screenshot) showed through the words: its shade, read once from its lower half by the backend (images.shade,
    // #5651), makes the gradient darker and reach higher; 0 (a photo, a dark picture, one not read) keeps the usual
    readonly property real shade: hasImage && story.image.shade > 0 ? Math.min(1, story.image.shade) : 0
    Rectangle {
        visible: card.kind === "cover" && card.hasImage
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: Math.min(card.height, Math.max(text.height + 2 * card.pad + 40 + 80 * card.shade,
                                               card.height * (0.62 + 0.3 * card.shade)))
        gradient: Gradient {
            GradientStop { position: 0.0; color: "transparent" }
            GradientStop { position: 0.45 - 0.2 * card.shade; color: Qt.rgba(0, 0, 0, 0.55 + 0.27 * card.shade) }
            GradientStop { position: 1.0; color: Qt.rgba(0, 0, 0, 0.88 + 0.08 * card.shade) }
        }
    }

    // The words: kicker, headline, excerpt
    Item {
        id: text
        readonly property real topY: card.kind === "top" ? pic.height : 0
        readonly property real leftX: card.kind === "side" ? pic.width : 0
        x: leftX + card.pad
        width: card.width - leftX - 2 * card.pad
        // A cover's words sit at its bottom, as high as they need; the others fill what the picture leaves
        height: card.kind === "cover" ? Math.min(card.height * 0.6, kicker.height + 14 + head.contentHeight + (excerpt.visible ? 10 + excerpt.height : 0))
                                      : card.height - topY - 2 * card.pad + (card.kind === "top" ? 6 : 0)
        y: card.kind === "cover" ? card.height - height - card.pad : topY + card.pad - (card.kind === "top" ? 6 : 0)
        // A story without a picture whose words don't fill its slot (a tall one, a short excerpt: IGN's old reviews)
        // stands in its middle, not at the top over an empty block (#5646). A transform, not y: the box keeps its size
        readonly property real used: excerpt.visible ? excerpt.y + excerpt.contentHeight : head.y + head.contentHeight
        transform: Translate { y: card.kind === "text" ? Math.max(0, Math.round((text.height - text.used) / 2)) : 0 }

        // A short bar in the theme's colour over a story without a picture, as a section mark in print
        Rectangle {
            visible: card.kind === "text"
            y: -10; width: 28; height: 3; color: c.primary
        }
        Text {
            id: kicker
            // In a side or text card it runs along the card's top, where the marks in the corner are: it ends before
            // them rather than under them (#5583)
            readonly property real marksX: marks.visible ? marks.x : readMark.visible ? readMark.x : card.width
            readonly property bool besideMarks: card.kind === "side" || card.kind === "text"
            width: besideMarks ? Math.max(0, Math.min(parent.width, marksX - 10 - parent.x)) : parent.width
            textFormat: Text.PlainText
            elide: Text.ElideRight
            text: (card.app.feedName(card.story.feed) + "  ·  " + card.app.ago(card.story.published)).toUpperCase()
            font.family: c.font; font.pixelSize: Theme.size.caption; font.letterSpacing: 1.2; font.weight: Theme.weight.medium
            color: card.kind === "cover" ? Qt.rgba(1, 1, 1, 0.78) : c.primary
        }
        Text {
            id: head
            y: kicker.height + 12
            width: parent.width
            height: card.kind === "cover" ? card.height * 0.5
                  : Math.max(30, parent.height - y - (card.kind === "text" ? Math.min(parent.height * 0.35, 90) : 0))
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            elide: Text.ElideRight
            fontSizeMode: Text.Fit
            minimumPixelSize: 15
            font.pixelSize: card.headMax
            // Newsreader's display cut, as a paper's front page (#5406): the UI around the cards is Inter, the
            // stories themselves keep the magazine's type
            font.family: card.t.display
            font.weight: card.kind === "cover" && card.cells >= 4 ? Font.DemiBold : Font.Medium
            // A lead's big type stays tight; the smaller cards' headlines need more air between their lines (#5662)
            lineHeight: card.cells >= 4 ? 1.06 : 1.18
            verticalAlignment: Text.AlignTop
            text: card.story.title || ""
            color: card.kind === "cover" ? "#ffffff" : c.title
            opacity: card.read ? 0.62 : 1
        }
        // The excerpt, as many lines as are left
        Text {
            id: excerpt
            readonly property int lineH: Math.round(font.pixelSize * 1.45)
            readonly property real room: card.kind === "cover" ? (card.cells >= 6 ? lineH * 2 : 0)
                                                              : parent.height - y
            visible: room >= lineH && text !== ""
            y: head.y + head.contentHeight + 12
            width: parent.width
            height: Math.floor(room / lineH) * lineH
            maximumLineCount: Math.max(1, Math.floor(room / lineH))
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            elide: Text.ElideRight
            lineHeightMode: Text.FixedHeight
            lineHeight: lineH
            text: card.story.summary || ""
            font.family: card.t.text
            font.pixelSize: card.cells >= 4 && card.kind === "text" ? 19 : 17
            color: card.kind === "cover" ? Qt.rgba(1, 1, 1, 0.82) : c.dim
        }
    }
    // Read: a small green check in the corner, on a dark disc so it shows over a picture too
    Rectangle {
        id: readMark
        visible: card.read
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
        width: 24; height: 24; radius: 12
        color: Qt.rgba(0, 0, 0, 0.62)
        Text {
            anchors.centerIn: parent
            text: Icons.g("check")
            font.family: Icons.family; font.pixelSize: 15
            color: c.ok
        }
    }
    // Read later and Saved, left of the check when there is one
    Text {
        id: marks
        visible: !!card.story.saved || !!card.story.later
        anchors.top: readMark.visible ? undefined : parent.top; anchors.topMargin: 12
        anchors.right: readMark.visible ? readMark.left : parent.right
        anchors.rightMargin: readMark.visible ? 8 : 12
        anchors.verticalCenter: readMark.visible ? readMark.verticalCenter : undefined
        text: [card.story.later ? Icons.g("clock") : "", card.story.saved ? Icons.g("bookmark") : ""].filter(x => x).join("  ")
        font.family: Icons.family; font.pixelSize: 15
        color: card.kind === "cover" || card.kind === "top" ? "#ffffff" : c.accent
    }

    // The keyboard's frame over the picture, which would hide a border of the card's own
    Rectangle {
        anchors.fill: parent
        z: 10
        color: "transparent"
        border.color: card.current ? c.frame : "transparent"
        border.width: 3
    }
}

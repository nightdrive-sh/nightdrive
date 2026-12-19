import QtQuick
import qs.kit as Kit

// Ask Claude's field in its box (#5486, the demo docs/demos/ask-claude/index.html): black, no edge, the text at the top
// (AskClaudeField), and under it a row with + (attach files) at the left, the attached pieces as chips beside it (the
// kit's ClaudePaste) and the send arrow at the right in a rounded square, the theme's colour once there is something to
// send. What Hyper Space offers (AskClaudeOffer, #5156) sits quietly between the + and the pieces (#5487). On Enter
// the words sent fade up out of the field (ghost), as the demo's Pop has them. While you dictate, the listening wave (AskClaudeListening) stands where the text is; while something Ask
// Claude needs is missing, AskClaudeSetup takes the box instead (needs).
// Its empty parts drag the whole of Ask Claude (dragged, to AskClaudeStack), and a double click there brings it back
// to the centre (recentred); a click there gives the field the keys.
Rectangle {
    id: b
    required property var look            // Kit.AppLook
    required property var cli             // Ask Claude's draft folder, for the pieces (ask-claude draft)
    required property var notice          // what couldn't be attached
    property var session: AskClaudeSession
    property bool dictating: false
    property var dictation: null
    property bool needs: false            // AskClaudeSetup in the field's place
    property bool canSend: true           // the arrow sends; not while Claude works or a card waits
    property bool draggable: true         // not in a window of its own (AskClaudeWindow)
    readonly property alias field: field
    readonly property alias pieces: pieces
    readonly property alias setup: setup
    // The offer: shown when offerText isn't ""
    property string offerText: ""
    property string offerGlyph: "paperclip"
    property bool offerMenu: false
    readonly property bool ghosting: ghostOut.running
    signal send(string text)
    signal offerTaken()
    signal offerMenuRequested(Item anchor)
    signal plus()
    signal dragged(real dx, real dy, bool done)
    signal recentred()

    // --- Tunables: the demo's ---
    // The demo's 15, and half of what its line height (1.45) adds over the font's own, so the first line sits as there
    readonly property int padTop: 15 + Math.max(0, Math.round((textSize * 1.45 - line.height) / 2))
    readonly property int padSide: 18
    readonly property int textSize: 17
    readonly property int toolsTop: 8
    readonly property int toolsBottom: 10
    readonly property int toolsSide: 10    // the + and the arrow from the box's sides (its padding less 8)
    readonly property int button: 32
    readonly property int buttonRadius: 10
    readonly property int toolsGap: 6
    readonly property int minH: 92
    readonly property int ghostFadeMs: 180   // the demo's #input.ghost: fading in .18 s, rising 10 px in .25 s
    readonly property int ghostRiseMs: 250
    readonly property int ghostRise: 10

    // The words just sent, fading up where they were while the field is empty again
    function ghost(text) {
        ghostText.text = text
        ghostOut.restart()
    }

    radius: 16
    color: Theme.bg
    implicitHeight: needs ? setup.implicitHeight + 2 * padSide
                          : Math.max(minH, padTop + field.height + toolsTop + tools.height + toolsBottom)

    // The empty parts: under everything else, so the text, the buttons and the chips keep their own clicks
    MouseArea {
        id: drag
        anchors.fill: parent
        cursorShape: b.draggable ? (pressed && moved ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.IBeamCursor
        property point from
        property point by                 // the last move, for a drag cut off before its release
        property bool moved: false
        // Scene coordinates, which don't move with the card as it follows the pointer
        function scene(m) { return mapToItem(null, m.x, m.y) }
        onPressed: m => { from = scene(m); moved = false }
        onPositionChanged: m => {
            if (!b.draggable) return
            const p = scene(m)
            if (!moved && Math.abs(p.x - from.x) + Math.abs(p.y - from.y) <= 3) return
            moved = true
            by = Qt.point(p.x - from.x, p.y - from.y)
            b.dragged(by.x, by.y, false)
        }
        onReleased: m => {
            if (moved) { const p = scene(m); b.dragged(p.x - from.x, p.y - from.y, true) }
            moved = false
            if (!b.needs) field.edit.forceActiveFocus()
        }
        // Closed mid-drag (Esc, Hyper Space): it ends where it was, as a release there would (review)
        onCanceled: { if (moved) b.dragged(by.x, by.y, true); moved = false }
        onDoubleClicked: if (b.draggable) b.recentred()
    }

    AskClaudeField {
        id: field
        visible: !b.needs
        x: b.padSide - 14     // its own view keeps 14 of room: its words start padSide from the box's edge
        y: b.padTop
        width: b.width - 2 * x
        baseSize: b.textSize - 2
        minHeight: Math.ceil(line.height)
        placeholderOpacity: 0.75
        opacity: b.dictating ? 0 : 1
        session: b.session
        pastes: pieces
    }
    FontMetrics { id: line; font { family: Theme.font; pixelSize: b.textSize } }
    Text {
        id: ghostText
        visible: ghostOut.running
        // Where the field's words are: its view keeps 14 of room, and its own pad above them
        x: field.x + 14
        y: field.y + field.pad
        width: field.width - 28
        height: Math.min(implicitHeight, field.height - 2 * field.pad)
        clip: true
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: Theme.text
        font: field.edit.font
        transform: Translate { id: ghostShift }
    }
    ParallelAnimation {
        id: ghostOut
        NumberAnimation { target: ghostText; property: "opacity"; from: 1; to: 0; duration: b.ghostFadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.25, 0.1, 0.25, 1, 1, 1] }
        NumberAnimation { target: ghostShift; property: "y"; from: 0; to: -b.ghostRise; duration: b.ghostRiseMs; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.25, 0.1, 0.25, 1, 1, 1] }
    }
    AskClaudeListening {
        visible: b.dictating && b.dictation !== null && !b.needs
        x: field.x
        width: field.width
        height: implicitHeight
        y: field.y + field.height / 2 - height / 2
        dictation: b.dictation
        running: visible
    }

    Item {
        id: tools
        visible: !b.needs
        x: b.toolsSide
        y: field.y + field.height + b.toolsTop
        width: b.width - 2 * b.toolsSide
        height: Math.max(b.button, pieces.visible ? pieces.height : 0)

        Rectangle {
            id: plusBtn
            anchors.bottom: parent.bottom
            width: b.button; height: b.button
            radius: b.buttonRadius
            color: plusHover.hovered ? Theme.hover : "transparent"
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g("plus")
                font.family: Icons.familyLight; font.pixelSize: 20
                color: plusHover.hovered ? Theme.accent : Theme.dim
            }
            HoverHandler { id: plusHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: b.plus() }
        }
        AskClaudeOffer {
            id: offer
            visible: b.offerText !== ""
            anchors { left: plusBtn.right; leftMargin: 2; bottom: parent.bottom }
            width: implicitWidth
            height: b.button
            // Half the row when pieces are there too, so they keep room beside it (review)
            maxWidth: (sendBtn.x - x - b.toolsGap) * (pieces.files.length ? 0.45 : 1)
            c: b.look
            text: b.offerText
            glyph: b.offerGlyph
            hasMenu: b.offerMenu
            onTaken: b.offerTaken()
            onMenuRequested: anchor => b.offerMenuRequested(anchor)
        }
        Kit.ClaudePaste {
            id: pieces
            anchors { left: offer.visible ? offer.right : plusBtn.right; leftMargin: b.toolsGap; bottom: parent.bottom }
            width: sendBtn.x - b.toolsGap - x
            spacing: b.toolsGap
            c: b.look
            cli: b.cli
            toast: b.notice
            onPasted: field.edit.forceActiveFocus()
        }
        Rectangle {
            id: sendBtn
            readonly property bool ready: b.canSend && field.text.trim() !== ""
            anchors { right: parent.right; bottom: parent.bottom }
            width: b.button; height: b.button
            radius: b.buttonRadius
            color: ready ? Theme.primary : Theme.sel
            Behavior on color { ColorAnimation { duration: 200 } }
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g("arrow-up")
                font.family: Icons.family; font.pixelSize: 17
                // The demo's dark ink on the theme's colour
                color: sendBtn.ready ? Theme.bg : Theme.dim
            }
            HoverHandler { cursorShape: sendBtn.ready ? Qt.PointingHandCursor : Qt.ArrowCursor }
            TapHandler { onTapped: if (sendBtn.ready) b.send(field.text) }
        }
    }

    AskClaudeSetup {
        id: setup
        visible: b.needs
        x: b.padSide; y: b.padSide
        width: b.width - 2 * b.padSide
        height: implicitHeight
        look: b.look
    }
}

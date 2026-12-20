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
// ↓ on the field's last line puts the keys on the row (rowKeys, #5568): the + and, when there is one, the offer, ← →
// between them. The arrow is left out: Enter in the field already sends, and its grey is how it looks when it can't.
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
    readonly property int toolsTop: 13     // the demo's 8, and 5 more: the row stood too close to the text (#5536)
    readonly property int toolsBottom: 7   // the demo's 10, less 3: the box's foot was roomier than its top (#5536)
    readonly property int toolsSide: 10    // the + and the arrow from the box's sides (its padding less 8)
    readonly property int sendInset: 4     // the arrow a little further in than the +, off the edge (#5536)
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

    // The row's keys, for the field (AskClaudeField.below). The field keeps the focus meanwhile, so a letter typed goes
    // into the text with no key lost: ↑, Esc (which doesn't close Ask Claude then) or typing gives the keys back
    QtObject {
        id: rowKeys
        property string at: ""                 // "plus", "offer"; "": the text has the keys
        readonly property bool active: at !== "" && !b.needs && !b.dictating
        readonly property var order: b.offerText !== "" ? ["plus", "offer"] : ["plus"]
        function enter() {
            if (b.needs || b.dictating) return false
            at = "plus"
            return true
        }
        function leave() { at = "" }
        function key(event) {
            const k = event.key
            const mods = event.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier)
            if (k === Qt.Key_Shift || k === Qt.Key_Control || k === Qt.Key_Alt || k === Qt.Key_Meta || k === Qt.Key_Super_L
                    || k === Qt.Key_Super_R) return false   // a modifier alone: the next key decides
            if (mods) { leave(); return false }
            const i = Math.max(0, order.indexOf(at))   // the offer may have gone meanwhile
            if (k === Qt.Key_Up || k === Qt.Key_Escape) leave()
            else if (k === Qt.Key_Down) at = order[i]
            else if (k === Qt.Key_Left) at = order[Math.max(0, i - 1)]
            else if (k === Qt.Key_Right) at = order[Math.min(order.length - 1, i + 1)]
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) {
                if (event.isAutoRepeat) return true
                const what = order[i]
                leave()
                if (what === "offer") b.offerTaken()
                else b.plus()
            } else { leave(); return false }
            return true
        }
    }

    radius: 16
    color: Theme.bg
    implicitHeight: needs ? setup.implicitHeight + 2 * padSide
                          : Math.max(minH, padTop + field.height + toolsTop + tools.height + toolsBottom)

    // The empty parts: under everything else, so the text, the buttons and the chips keep their own clicks
    AskClaudeDragArea {
        anchors.fill: parent
        draggable: b.draggable
        openCursor: b.draggable ? Qt.OpenHandCursor : Qt.IBeamCursor
        onDragged: (dx, dy, done) => b.dragged(dx, dy, done)
        onRecentred: b.recentred()
        onLetGo: { rowKeys.leave(); if (!b.needs) field.edit.forceActiveFocus() }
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
        below: rowKeys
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
            // The keys on it: the kit's picked (Kit.AppIconButton), the selection's ground and the glyph in text colour
            readonly property bool keyed: rowKeys.active && rowKeys.at === "plus"
            color: keyed ? Theme.sel : plusHover.hovered ? Theme.hover : "transparent"
            Text {
                anchors.centerIn: parent
                textFormat: Text.PlainText
                text: Icons.g("plus")
                font.family: Icons.familyLight; font.pixelSize: 20
                color: plusHover.hovered ? Theme.accent : plusBtn.keyed ? Theme.text : Theme.dim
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
            picked: rowKeys.active && rowKeys.at === "offer"
            onTaken: b.offerTaken()
            onMenuRequested: anchor => b.offerMenuRequested(anchor)
        }
        Kit.ClaudePaste {
            id: pieces
            anchors { left: offer.visible ? offer.right : plusBtn.right; leftMargin: b.toolsGap; bottom: parent.bottom
                      bottomMargin: (b.button - 26) / 2 }   // the compact chips centred on the + and the arrow
            width: sendBtn.x - b.toolsGap - x
            spacing: b.toolsGap
            compact: true          // the demo's 26 px chips
            c: b.look
            cli: b.cli
            toast: b.notice
            onPasted: field.edit.forceActiveFocus()
        }
        Rectangle {
            id: sendBtn
            readonly property bool ready: b.canSend && field.text.trim() !== ""
            anchors { right: parent.right; rightMargin: b.sendInset; bottom: parent.bottom }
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

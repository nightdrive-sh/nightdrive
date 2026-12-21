import QtQuick
import "kit/Words.js" as Words

// Ask Claude's field: one line in the look of the launcher's search field, but it wraps into more lines as the request
// grows, up to maxLines and then scrolls, and its font gets a little smaller the longer the text is, so a long request
// still fits in view. Enter sends it (sent), Shift+Enter starts a new line, ⌃C stops Claude, ⌘N starts a new
// conversation (newChat), Esc leaves (leaving), PgUp / PgDn are the conversation's (paged); the view decides what those
// do. ↓ on the last line puts the keys on the row under the field (below). ⌘Enter, ⌘⌥Enter and ⌘⌃Enter are Hyprland's keys and come over IPC, which reads `text` (AskClaudeSession.draft).
// It knows nothing of where it is shown (Ask Claude's toast, AskClaudePanel.qml, Dashboard #1895).
Item {
    id: f
    property int baseSize: 17                  // the view's own text size; the field's is a little bigger
    property int fontWeight: Theme.weight.normal   // the launcher's (#3977: Light read thin in Inter)
    property int minHeight: 44                 // one line's height, as the launcher's search field
    property string placeholder: "Ask Claude…"
    property real placeholderOpacity: 0.6
    readonly property alias text: edit.text
    readonly property alias edit: edit    // for ⌘⌫ / ⌥⌫ (Words.deleteBack, from Launcher.qml's IPC)
    signal sent(string text)
    signal newChat()
    signal history()                           // ⌘H: earlier conversations, the ↑ list grown (AskClaudeStart, #5611)
    signal leaving(string text)
    signal refused()                            // Enter with nothing to send
    signal paged(int dir)                       // PgUp (-1) / PgDn (1): the conversation's, not the field's
    signal detach(string text)                  // ⌘O: the conversation into a window of its own (#4502)
    signal settings()                           // ⌘,: Settings › Ask Claude, as an app's ⌘, opens its settings (#4945)
    property var session: AskClaudeSession      // whose busy, stop and card the keys act on (a window's own, #4502)
    // ⌘C / ⌃C with nothing selected here: the view copies what is selected in the conversation (#1904); true = it did
    property var copyElsewhere: () => false
    // ↑ in the empty field: the view's start takes the keys (AskClaudeStart, #4945); true = it did
    property var upward: () => false
    // ⌘V with a picture on the clipboard: it goes there as a piece (the kit's ClaudePaste, #4440); text pastes as ever
    property var pastes: null
    // Tab: what Hyper Space offers above the field is attached (AskClaudeOffer, #5156); true = there was one
    property var offer: () => false
    // ↓ on the last line (or in the empty field): the row under the field takes the keys (AskClaudeFieldBox's rowKeys,
    // #5568). It asks its key(event) first while active; false lets the key go on here (typing gives the keys back)
    property var below: null
    readonly property bool belowKeyed: below !== null && below.active

    // --- Tunables ---
    readonly property int bigSize: baseSize + 2   // the search field's size
    readonly property int maxLines: 8                      // lines in view before the field scrolls
    // Above and below the text: one line of the search field's font centred in its minHeight, as TextInput centres it,
    // so the text stays where it was when the search turns into this field
    readonly property real pad: Math.floor((minHeight - bigLine.height) / 2)
    FontMetrics { id: bigLine; font { family: Theme.font; pixelSize: f.bigSize; weight: f.fontWeight } }

    // One size whatever its length: it used to shrink for a long text, which a paste made jump (#3428)
    readonly property real size: bigSize
    FontMetrics { id: lineMetrics; font: edit.font }
    readonly property real lineH: lineMetrics.height

    implicitHeight: Math.max(minHeight, Math.min(edit.contentHeight, maxLines * lineH) + 2 * pad)

    // Opens with the search's text, the cursor at its end, ready to go on writing
    function begin(text) {
        edit.text = text
        edit.cursorPosition = edit.length
        edit.forceActiveFocus()
    }

    // No "Ask Claude ›" before it, unlike other levels' fields: the text gets the card's whole width, as in the search
    Text {      // as the search field shows nothing when empty, but here there's a field to explain
        visible: edit.text === ""
        anchors { left: view.left; top: view.top }
        text: f.placeholder
        color: Theme.dim
        opacity: f.placeholderOpacity
        font: edit.font
    }

    Flickable {
        id: view
        anchors { fill: parent; topMargin: f.pad; bottomMargin: f.pad; leftMargin: 14; rightMargin: 14 }
        contentWidth: width
        contentHeight: edit.contentHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        // The cursor's line stays in view when the text is taller than the field
        function follow(r) {
            if (contentY > r.y) contentY = r.y
            else if (contentY + height < r.y + r.height) contentY = r.y + r.height - height
        }

        TextEdit {
            id: edit
            width: view.width
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            color: Theme.text
            selectionColor: Theme.sel
            selectByMouse: true
            // The demo's caret: the theme's colour (#5488), as the kit's editor has it
            cursorDelegate: Rectangle { width: 2; color: Theme.primary; visible: edit.cursorVisible && !f.belowKeyed }
            font { family: Theme.font; pixelSize: Math.round(f.size); weight: f.fontWeight }
            onCursorRectangleChanged: view.follow(cursorRectangle)
            // Text changed by other means than a key here (⌘⌫ over IPC, a paste with the mouse) is typing too
            onTextChanged: if (f.session.pendingCard) f.session.card.disarm()
            // A click elsewhere takes the keys away: the row's highlight goes with them
            onActiveFocusChanged: if (!activeFocus && f.belowKeyed) f.below.leave()
            Keys.onPressed: event => {
                const shift = event.modifiers & Qt.ShiftModifier
                // ⌘N arrives as Ctrl+N or as Meta+N, depending on what's between (keyd)
                const cmd = event.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                const card = f.session.pendingCard ? f.session.card : null
                const plain = !(event.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier))
                // The row under the field has the keys: its own first (↑ / Esc back, ← →, Enter), the rest goes on
                // here as ever once it has let go. A card of Claude's takes them back for its Enter and Esc
                if (f.belowKeyed) {
                    if (card) f.below.leave()
                    else if (f.below.key(event)) { event.accepted = true; return }
                }
                // ↓ moves the cursor as ever, and only from the last line on (or in the empty field) to the row
                if (event.key === Qt.Key_Down && plain && !card && f.below
                        && (text === "" || cursorRectangle.y >= positionToRectangle(length).y) && f.below.enter()) {
                    event.accepted = true; return
                }
                // Claude's card in the conversation: Enter allows (not a held key, and only after a quiet second and a
                // moment, as the card's own rule), Esc denies; the rest still edits the text. Any other key, and an
                // Enter too early, is typing: it disarms the card, so an Enter meant to send the text never allows it
                const enter = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
                if (card && !(enter && !event.isAutoRepeat && card.keyArmed) && event.key !== Qt.Key_Escape) card.disarm()
                if (!card && f.pastes && f.pastes.isPaste(event)) {
                    f.pastes.paste(edit); event.accepted = true
                } else if (card && enter) {
                    if (!event.isAutoRepeat && card.keyArmed) card.decide("allow")
                    event.accepted = true
                } else if (card && event.key === Qt.Key_Escape) {
                    card.decide("deny"); event.accepted = true
                } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                    if (shift) insert(cursorPosition, "\n")
                    else if (text.trim() === "") f.refused()
                    else f.sent(text)
                    event.accepted = true
                } else if (((cmd && event.key === Qt.Key_C) || ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_Insert))
                           && selectedText === "" && f.copyElsewhere()) {
                    // The conversation's selection: a copy wins over stopping Claude. ⌘C comes as Ctrl+Insert
                    // (Hyprland's send_shortcut, hypr/bindings.lua), ⌃C as itself
                    event.accepted = true
                } else if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_C && selectedText === "" && f.session.busy) {
                    f.session.stop(); event.accepted = true   // ⌃C as in a terminal; with a selection it copies
                } else if (cmd && event.key === Qt.Key_N) {
                    f.newChat(); event.accepted = true
                } else if (cmd && event.key === Qt.Key_O) {
                    f.detach(text); event.accepted = true
                } else if (cmd && event.key === Qt.Key_H) {
                    f.history(); event.accepted = true
                } else if (cmd && event.key === Qt.Key_Comma) {
                    f.settings(); event.accepted = true
                } else if (event.key === Qt.Key_Backspace && (event.modifiers & Qt.MetaModifier) && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier))) {
                    // ⌘⌫ to the line's start: keyd sends it as Meta+Backspace over a Nightdrive window (plugins/keyd/app.conf,
                    // #4806), which a TextEdit ignores
                    Words.deleteBack(edit, false); event.accepted = true
                } else if (event.key === Qt.Key_Up && !card && text === "" && !(event.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier))
                           && f.upward()) {
                    event.accepted = true
                } else if (event.key === Qt.Key_Tab && !card && !(event.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier))) {
                    f.offer(); event.accepted = true   // never a tab character, nor the focus moving on
                } else if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown) {
                    f.paged(event.key === Qt.Key_PageUp ? -1 : 1); event.accepted = true
                } else if (event.key === Qt.Key_Escape) {
                    f.leaving(text); event.accepted = true
                } else if ((event.modifiers & Qt.AltModifier) && (event.key === Qt.Key_Left || event.key === Qt.Key_Right)) {
                    // ⌥← / ⌥→ by word, as in the search field
                    const pos = Words.pos(text, cursorPosition, event.key === Qt.Key_Left ? -1 : 1)
                    if (shift) moveCursorSelection(pos, TextEdit.SelectCharacters)
                    else { deselect(); cursorPosition = pos }
                    event.accepted = true
                }
            }
        }
    }
}

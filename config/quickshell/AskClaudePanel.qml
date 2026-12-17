import QtQuick
import Quickshell
import qs.kit as Kit
import "AskClaudeKeys.js" as Keys

// Ask Claude's toast once it is written in (AskClaudeToast.qml, Dashboard #1895): the field (AskClaudeField), the conversation (AskClaudeThread, from AskClaudeSession) and its keys (KeyFooter). As in a chat,
// the field is under the conversation, so the newest message is always just above it, where you wrote (the user's
// choice, #1895); a new conversation is the field alone, so dictated text still appears where the wave was.
// fieldOnTop puts it above instead. A new conversation has its start there instead (AskClaudeStart, #4945): a heading,
// suggestions and your recent requests, which ↑ from the empty field picks from. While you dictate, a wave across the field (AskClaudeListening) stands in its place.
// A long conversation scrolls inside it: the toast stays within maxHeight.
// Above the field are the pieces that go with the next request (#4440, the kit's ClaudePaste): a picture pasted (⌘V),
// files dropped anywhere on the card, and what was gathered from a window (attach: send-capture's folder,
// AskClaudeCapture), each with its ×; the capture's has a ▾ too, its other parts. Under them, what Hyper Space found
// selected in the window waits as an offer until Tab or a click takes it (offer, AskClaudeOffer, #5156).
// A window's whole content too (AskClaudeWindow, #4502): windowed, its own session, no history or new chat.
// They wait there while Claude is busy, and go with Enter (ask-claude --attach; ask-claude.d/draft.py keeps them till then).
// While Claude Code, its sign-in or Nightdrive's tools are missing, AskClaudeSetup is in the field's place (needs, #4568);
// what was written waits in the field behind it.
Item {
    id: p
    property int maxHeight: 600
    property bool fieldOnTop: false
    property bool dictating: false
    property bool listenOnly: false       // opened to listen (#1996): no keys yet, so no footer either
    property var dictation: null          // Dictation, for the listening wave
    readonly property alias field: field
    // ⌘H: the earlier conversations in the card, where the conversation and the field were (AskClaudeHistory, #3713)
    property bool browsing: false
    property bool windowed: false
    signal close()

    function showHistory() { if (!windowed) { browsing = true; history.start() } }
    function hideHistory() { browsing = false; takeKeys() }
    // The keys back, to the list or the field (from a card or prompt that had them)
    function takeKeys() { if (browsing) history.forceActiveFocus(); else if (needs) setup.forceActiveFocus(); else field.edit.forceActiveFocus() }
    // Something Ask Claude needs is missing. Not over a running turn, nor a card of another Claude's, which Enter answers
    readonly property bool needs: AskClaudeReady.missing !== "" && !session.busy && !session.pendingCard
    onNeedsChanged: takeKeys()
    // Whatever gives the field the keys (an opening, a dictation's text) gives them to what is in its place
    Connections {
        target: field.edit
        function onActiveFocusChanged() { if (field.edit.activeFocus && p.needs) Qt.callLater(p.takeKeys) }
    }

    function refuse() { Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/sounds", "event", "error"]) }

    // --- Tunables ---
    readonly property int pad: 18           // the card's edge to its content (10 till #3977: tight, Jari wanted more room)
    readonly property int gap: 6            // between the field, the conversation and the footer
    readonly property int footerGap: 11     // between the field and the keys under it, a little more (Jari, #3977)
    readonly property int fieldFontSize: 12 // the field's base (its text is 2 px bigger: AskClaudeField.bigSize)
    readonly property int fieldPad: 11      // above and below the field's text
    // The field's one line: its big text's height and fieldPad on each side (the launcher's is 44)
    readonly property int lineH: Math.ceil(fieldLine.height) + 2 * fieldPad
    FontMetrics { id: fieldLine; font { family: Theme.font; pixelSize: p.fieldFontSize + 2 } }
    // The conversation's base: its messages are 2 px smaller, 14 as Tasks' (#3977), the steps 3 px smaller
    readonly property int threadFontSize: Theme.size.text + 2
    readonly property int fieldAbove: 10    // more room between the conversation and the field
    readonly property int startGap: 20      // and between the start's last line and the field
    readonly property real captureDelay: 0.3  // s from closing the card to About this window's capture: a frame or two
    readonly property color fieldColor: Theme.sel   // your requests' bubbles: the theme's highlight, clear on the glass
    readonly property int fieldSide: 6      // and on its left and right, inside the card's pad (the keys keep in line)
    property color background: "transparent"   // the card's, for the conversation's fade

    property var session: AskClaudeSession
    // A card from another Claude (a terminal's) can come with no conversation here: it is shown all the same, as Enter in
    // the field answers it (Dashboard #1921)
    readonly property bool hasThread: session.entries.length > 0 || session.busy || session.pendingCard
    // The field and its pieces above it
    readonly property real piecesH: pieces.visible ? pieces.height + gap + 2 : 0
    readonly property real offerH: offerChip.visible ? offerChip.height + gap + 2 : 0
    readonly property real fieldH: needs ? setup.height : field.height + piecesH + offerH
    readonly property real threadH: hasThread ? thread.height + gap + fieldAbove : 0
    // A new conversation's start, where the conversation will be: not in a window (one conversation), nor while it only
    // listens, nor over the history or what is missing
    readonly property bool starting: !hasThread && !browsing && !needs && !windowed && !listenOnly
    readonly property real startH: starting ? start.implicitHeight + startGap : 0
    readonly property real aboveH: threadH + startH    // one of them at most
    // The other keys under the field, which keeps the whole width (#3704)
    readonly property real footerH: footer.visible ? footer.height + footerGap : 0
    readonly property int topPad: pad + fieldSide   // above the first thing: as the field's sides, so they line up
    implicitHeight: topPad + pad + (browsing ? history.implicitHeight : fieldH + aboveH) + footerH

    // A selection in the conversation (#1904): ⌘C copies it, and the footer says so for a moment once it has
    property bool copied: false
    Timer { id: copiedTimer; interval: 1500; onTriggered: p.copied = false }
    readonly property string copyKey: copied ? "Cmd+C: copied" : thread.selectedText !== "" ? "Cmd+C: copy" : ""
    // Enter's action is a small tile inside the field, at its right end (#3704); the other keys stay beside it, quiet
    readonly property string sendKey: listenOnly || session.pendingCard || session.busy || needs ? "" : "Enter: send"
    readonly property string keys: Keys.footer({ listenOnly: listenOnly, browsing: browsing, windowed: windowed, card: session.pendingCard,
                                                 busy: session.busy, needs: needs ? AskClaudeReady.missing : "", talked: session.entries.length > 0, copy: copyKey,
                                                 picking: start.picking, up: starting && field.text === "" ? start.upHint : "" })

    Item {
        id: fieldRow
        visible: !p.browsing && !p.needs
        x: p.pad + p.fieldSide
        y: (p.fieldOnTop ? p.topPad : p.topPad + p.aboveH) + p.piecesH + p.offerH
        width: p.width - 2 * (p.pad + p.fieldSide)
        height: field.height

        // The field in a box of its own with the send arrow at its right, as Tasks' message field (Jari, #3977): the
        // "↵ Send" tile went, ⏎ still sends
        Rectangle {
            id: fieldBox
            width: parent.width
            height: field.height
            radius: 12
            color: Qt.rgba(Theme.bg.r, Theme.bg.g, Theme.bg.b, 0.55)
            border.width: 1
            border.color: field.edit.activeFocus ? Qt.rgba(Theme.primary.r, Theme.primary.g, Theme.primary.b, 0.6) : Theme.border
        }
        // On the field's last line, as Tasks' arrow: the theme's colour once there is something to send
        Text {
            id: sendArrow
            visible: p.sendKey !== ""
            anchors { right: fieldBox.right; rightMargin: 16 }
            y: fieldBox.height - field.minHeight / 2 - height / 2
            text: Icons.g("arrow-up")
            font.family: Icons.familyMedium; font.pixelSize: 18
            color: field.text.trim() ? Theme.primary : Qt.darker(Theme.dim, 1.4)
            TapHandler { onTapped: p.send(field.text) }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
        AskClaudeField {
            id: field
            x: 4           // the field keeps its own left room: its words 16 from the box's edge, as Tasks'
            width: fieldBox.width - 4 - (sendArrow.visible ? 16 + sendArrow.width + 12 : 16)
            baseSize: p.fieldFontSize
            minHeight: p.lineH
            // Claude asks about a dictation (#3155): write or dictate the answer
            placeholder: p.session.look !== "" ? "Answer, or dictate…" : p.session.entries.length ? "Send message…" : "Ask Claude…"
            opacity: p.dictating ? 0 : 1
            // One still running: the text waits in the field
            onSent: text => p.send(text)
            pastes: pieces
            offer: () => capture.takeOffer()
            session: p.session
            onNewChat: if (!p.windowed) { p.session.reset(); field.begin("") }
            onHistory: p.showHistory()
            // Into a window of its own (#4502), with what was written; the toast is empty again for a new one
            onDetach: text => {
                if (p.windowed || !AskClaudeSession.detach(text)) { p.refuse(); return }
                field.begin("")
                p.close()
            }
            onLeaving: p.close()
            // In the launcher, which closes the toast as it opens (shell.qml); what was written waits in the field
            onSettings: Quickshell.execDetached(["qs", "ipc", "call", "launcher", "openLevel", "askclaudeprefs"])
            onRefused: p.refuse()
            onPaged: dir => thread.page(dir)
            copyElsewhere: () => { if (!thread.copySelection()) return false; p.copied = true; copiedTimer.restart(); return true }
            upward: () => p.starting && start.enter()
        }
        AskClaudeListening {
            visible: p.dictating && p.dictation !== null
            width: field.width
            dictation: p.dictation
            running: visible
            anchors.verticalCenter: field.verticalCenter
        }
    }

    AskClaudeSetup {
        id: setup
        visible: p.needs && !p.browsing
        x: p.pad + p.fieldSide
        y: p.fieldOnTop ? p.topPad : p.topPad + p.aboveH
        width: p.width - 2 * x
        height: implicitHeight
        look: look
        onLeaving: p.close()
    }

    // The pieces: the kit's ClaudePaste, with Ask Claude's draft folder (ask-claude draft) for Tasks' paste
    Kit.AppLook { id: look }
    Kit.AppCli {
        id: draftCli
        command: [p.session.script, "draft"]
        failure: "That couldn't be attached."
    }
    // What couldn't be attached (too big, a folder) says so as a notification: the card has no toast of its own
    QtObject {
        id: notice
        function show(text, opts) {
            Quickshell.execDetached(["notify-send", "-a", "Ask Claude", "-i", "dialog-warning", "Not attached", text])
        }
    }
    Kit.ClaudePaste {
        id: pieces
        visible: files.length > 0 && !p.browsing && !p.needs
        x: p.pad + p.fieldSide
        y: fieldRow.y - p.offerH - p.piecesH
        width: fieldRow.width
        c: look
        cli: draftCli
        toast: notice
        onPasted: field.edit.forceActiveFocus()
        onMenuRequested: (i, anchor) => capture.openMenu(i, anchor)
    }
    Connections {
        target: p.session
        // The turn didn't start (an attachment too big, too many): they wait in the field again, before any added since
        function onPiecesReturned(files) { pieces.files = files.concat(pieces.files) }
        // Nor did it without Claude Code or the tools: the words wait too, after any written there, until they're on
        function onNotReady(text) {
            const before = field.text.trim()
            field.begin(before !== "" ? before + " " + text : text)
        }
    }
    // One still running, or nothing written: the text and the pieces wait in the field
    function send(text) {
        if (p.session.ask(text, false, pieces.files)) { pieces.files = []; field.begin("") }
        else p.refuse()
    }
    // What hypr/scripts/send-capture gathered in dir (askClaude attach, About this window, #4441): the part that goes by default as a
    // piece, the rest in its menu (AskClaudeCapture). "nothing" when it gathered nothing at all
    AskClaudeCapture {
        id: capture
        pieces: pieces
        cli: draftCli
        notice: notice
        look: look
        anchorItem: fieldRow
    }
    function attach(dir) { return capture.attach(dir) }
    // What Hyper Space gathered (askClaude offer, #5156): offered, not attached. "nothing" when there is no offer
    function offer(dir) { return capture.offer(dir) }
    function dropOffer() { capture.dropOffer() }
    AskClaudeOffer {
        id: offerChip
        visible: capture.offered !== "" && !p.browsing && !p.needs && !p.windowed
        x: p.pad + p.fieldSide
        y: fieldRow.y - p.offerH
        c: look
        text: capture.offerText
        glyph: capture.offerGlyph
        hasMenu: capture.offered !== "" && capture.others().length > 0
        onTaken: { capture.takeOffer(); field.edit.forceActiveFocus() }
        onMenuRequested: anchor => capture.openMenu(-1, anchor)
    }
    // Files dropped anywhere on the card go with the next request
    DropArea {
        anchors.fill: parent
        keys: ["text/uri-list"]
        onEntered: d => { if (p.browsing || !d.urls.some(u => u.toString().startsWith("file:///"))) d.accepted = false }
        onDropped: d => {
            const paths = d.urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, ""))).filter(f => f.startsWith("/"))
            if (p.dropFiles(paths)) d.acceptProposedAction()
        }
    }
    // The card's drop, and the bottom bar's button's (AskClaudeToast, #4999): the field takes the keys for the question
    function dropFiles(paths) {
        if (!pieces.drop(paths)) return false
        p.takeKeys()
        return true
    }

    AskClaudeThread {
        id: thread
        visible: p.hasThread && !p.browsing
        x: p.pad
        y: p.fieldOnTop ? p.topPad + p.fieldH + p.gap : p.topPad
        width: p.width - 2 * x
        maxHeight: Math.max(120, p.maxHeight - p.topPad - p.pad - p.fieldH - p.gap - p.fieldAbove - p.footerH)
        fontSize: p.threadFontSize
        fadeColor: p.background
        youColor: p.fieldColor
        youInset: p.fieldSide   // the bubbles end where the line and the field do
        session: p.session
    }

    AskClaudeStart {
        id: start
        visible: p.starting
        x: p.pad + p.fieldSide
        y: p.fieldOnTop ? p.topPad + p.fieldH + p.startGap : p.topPad
        width: p.width - 2 * x
        session: p.session
        selColor: p.fieldColor
        onBack: p.takeKeys()
        onTyped: text => field.begin(field.text + text)
        // A suggestion goes alone: what was written and pasted for another request stays in the field for it (review)
        onAsked: text => { if (!p.session.ask(text, false, [])) p.refuse() }
        onRefused: p.refuse()
        onSettings: field.settings()
        // A capture with the window's screenshot as its piece (send-capture --shot): it gathers from the window behind and comes
        // back here as a piece. The card
        // closes first and the capture waits for it to be gone, or its screenshot would have the card over the window,
        // and the window has the keyboard back for a file manager's copy (review); `attach` opens the card again
        onCapture: {
            p.close()
            Quickshell.execDetached(["bash", "-c", 'sleep "$1" && exec "$2" "$3"', "_", String(p.captureDelay),
                                     Quickshell.env("HOME") + "/.config/hypr/scripts/send-capture", "--shot"])
        }
    }

    // No line between the conversation and the field (#3977): the field's own box sets it apart, as in Tasks
    AskClaudeHistory {
        id: history
        visible: p.browsing
        x: p.pad
        y: p.topPad
        width: p.width - 2 * x
        maxHeight: Math.max(120, p.maxHeight - p.topPad - p.pad - p.footerH)
        fontSize: p.threadFontSize
        selColor: p.fieldColor
        onBack: p.hideHistory()
        onOpened: p.hideHistory()
        onRefused: p.refuse()
    }
    KeyFooter {
        id: footer
        visible: text !== ""
        quiet: true
        opacity: 0.7     // further back than Send: they're seldom what you want
        capTint: 0.12    // the caps a little lighter than Kit.Key's 0.08, which the opacity darkens
        capSize: 19      // smaller than the launcher's: a quiet line under the field (Jari, #3977)
        anchors { right: parent.right; rightMargin: p.pad + p.fieldSide }
        y: p.height - p.pad - height
        maxWidth: p.width - 2 * p.pad
        text: p.keys
    }
}

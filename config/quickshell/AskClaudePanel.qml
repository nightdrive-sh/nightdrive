import QtQuick
import QtQuick.Effects
import Quickshell
import qs.kit as Kit
import "AskClaudeKeys.js" as Keys

// Ask Claude once it is written in (AskClaudeToast.qml, Dashboard #1895), as the demo docs/demos/ask-claude/index.html
// lays it out (#5486): the field in a black box of its own at the foot (AskClaudeFieldBox: the text, +, the pieces as
// chips, the send arrow), and above it, once there is one, the conversation in a card of its own (AskClaudeThread, from
// AskClaudeSession) with its keys (KeyFooter) at the card's foot. A new conversation is the field alone; ↑ from the empty
// field opens its start above it (AskClaudeStart, #4945): suggestions and your recent requests to pick from.
// While you dictate, a wave in the field (AskClaudeListening) stands in its place.
// A long conversation scrolls inside its card: the whole stays within maxHeight.
// The pieces that go with the next request sit beside the + (#4440, the kit's ClaudePaste): a picture pasted (⌘V),
// files dropped anywhere on it or picked with +, and what was gathered from a window (attach: send-capture's folder,
// AskClaudeCapture), each with its ×; the capture's has a ▾ too, its other parts. Above the field, what Hyper Space found
// selected in the window waits as an offer beside the + until Tab or a click takes it (offer, AskClaudeOffer, #5156).
// The demo's Pop (#5487): Enter fades the words up out of the field (AskClaudeFieldBox.ghost) and folds it away
// (folded); the conversation's card grows above it (AskClaudeThread plays the turn's motion). Once answered, its last
// answer says "Type to go on · Esc closes": a key (the field keeps the keys while folded, so it is the field's first
// letter) or a click on the card brings the field back under the card (replying).
// A window's whole content too (AskClaudeWindow, #4502): windowed, its own session, no history, new chat or dragging.
// They wait there while Claude is busy, and go with Enter (ask-claude --attach; ask-claude.d/draft.py keeps them till then).
// While Claude Code, its sign-in or Nightdrive's tools are missing, AskClaudeSetup is in the field's box (needs, #4568);
// what was written waits in the field behind it.
// The field's and the card's empty parts drag the whole (dragged, AskClaudeStack keeps the place); a double click there
// centres it again (recentred).
Item {
    id: p
    property int maxHeight: 600
    property bool dictating: false
    property bool listenOnly: false       // opened to listen (#1996): no keys yet, so no footer either
    property var dictation: null          // Dictation, for the listening wave
    readonly property alias field: fieldBox.field
    // ⌘H: the earlier conversations in the card, where the conversation was; the field goes meanwhile (AskClaudeHistory, #3713)
    property bool browsing: false
    property bool windowed: false
    property color cardColor: Theme.bg            // the boxes' (a window's are on its own glass: transparent)
    property color background: "transparent"      // behind the card, for the conversation's fade where the card has none
    readonly property bool shadows: !windowed
    signal close()
    signal dragged(real dx, real dy, bool done)
    signal recentred()

    function showHistory() { if (!windowed) { browsing = true; history.start() } }
    function hideHistory() { browsing = false; takeKeys() }
    // The keys back, to the list or the field (from a card or prompt that had them)
    function takeKeys() { if (browsing) history.forceActiveFocus(); else if (needs) fieldBox.setup.forceActiveFocus(); else field.edit.forceActiveFocus() }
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
    readonly property int pad: 18           // the conversation's card's edge to its content
    readonly property int boxGap: 8         // between the card, the offer and the field (the demo's)
    readonly property int boxRadius: 16
    readonly property int footerGap: 11     // between the conversation and the keys under it
    // The conversation's base: its messages are 2 px smaller, 14 as Tasks' (#3977), the steps 3 px smaller
    readonly property int threadFontSize: Theme.size.text + 2
    readonly property real captureDelay: 0.3  // s from closing the card to About this window's capture: a frame or two
    readonly property color fieldColor: Theme.sel   // your requests' bubbles: the theme's highlight

    property var session: AskClaudeSession
    // A card from another Claude (a terminal's) can come with no conversation here: it is shown all the same, as Enter in
    // the field answers it (Dashboard #1921)
    readonly property bool hasThread: session.entries.length > 0 || session.busy || session.pendingCard
    // A new conversation's start, opened with ↑ from the empty field: not in a window (one conversation), nor while it
    // only listens, nor over the history or what is missing
    property bool startOpen: false
    readonly property bool startable: !hasThread && !browsing && !needs && !windowed && !listenOnly
    readonly property bool starting: startOpen && startable
    // The start's card pops in as the demo's Ask Claude does (#5486, Jari 19.12.): from a little lower and smaller,
    // fading up, and goes the same way, shown meanwhile (leaving)
    readonly property bool startLeaving: leaveTimer.running
    readonly property bool startShown: starting || startLeaving
    readonly property bool cardShown: browsing || hasThread || startShown
    readonly property int popInMs: 320
    readonly property int fadeInMs: 220
    readonly property int popOutMs: 200
    readonly property int fadeOutMs: 160
    readonly property real popFrom: 0.97
    readonly property int liftFrom: 14
    onStartingChanged: {
        if (starting) {
            leaveTimer.stop(); cardOut.stop(); cardIn.restart(); start.playIn()
        } else if (!hasThread && !browsing) {
            cardIn.stop(); leaveTimer.restart(); cardOut.restart()
        }
    }
    // A conversation or the history takes the card: as itself, whatever the start's motion was
    onHasThreadChanged: { if (hasThread) settleCard(); else replying = false }
    onBrowsingChanged: if (browsing) settleCard()
    function settleCard() {
        cardIn.stop(); cardOut.stop(); leaveTimer.stop()
        card.opacity = 1; card.lift = 0; card.pop = 1
    }
    Timer { id: leaveTimer; interval: p.popOutMs; onTriggered: p.settleCard() }
    ParallelAnimation {
        id: cardIn
        NumberAnimation { target: card; property: "opacity"; from: 0; to: 1; duration: p.fadeInMs; easing.type: Easing.OutQuad }
        NumberAnimation { target: card; property: "lift"; from: p.liftFrom; to: 0; duration: p.popInMs; easing.type: Easing.OutBack; easing.overshoot: 1.0 }
        NumberAnimation { target: card; property: "pop"; from: p.popFrom; to: 1; duration: p.popInMs; easing.type: Easing.OutBack; easing.overshoot: 1.0 }
    }
    ParallelAnimation {
        id: cardOut
        NumberAnimation { target: card; property: "opacity"; to: 0; duration: p.fadeOutMs; easing.type: Easing.OutQuad }
        NumberAnimation { target: card; property: "lift"; to: p.liftFrom; duration: p.popOutMs; easing.type: Easing.InQuad }
        NumberAnimation { target: card; property: "pop"; to: p.popFrom; duration: p.popOutMs; easing.type: Easing.InQuad }
    }
    implicitHeight: col.implicitHeight

    // A selection in the conversation (#1904): ⌘C copies it, and the footer says so for a moment once it has
    property bool copied: false
    Timer { id: copiedTimer; interval: 1500; onTriggered: p.copied = false }
    readonly property string copyKey: copied ? "Cmd+C: copied" : thread.selectedText !== "" ? "Cmd+C: copy" : ""
    readonly property bool canSend: !listenOnly && !session.pendingCard && !session.busy && !needs

    // --- The field folded away under a conversation (#5487) ---
    // Until you go on: a key, a click on the card, or something for the next request (words, pieces, an offer, what is
    // missing, a dictation, Claude's question about one). A window's field stays: it has no other way in
    property bool replying: false
    readonly property bool folded: hasThread && !windowed && !replying && !browsing && !sendHold.running
                                   && field.text === "" && pieces.files.length === 0 && capture.offered === ""
                                   && !needs && !dictating && !listenOnly && session.look === ""
                                   && !thread.empty    // a request from the launcher has no sendHold: not before the card shows
    readonly property int foldMs: 280        // the demo's .fold: its rows .28 s, its opacity .21 s
    readonly property int foldFadeMs: 210
    readonly property int sendHoldMs: 130    // the words fade up a moment before the field folds
    readonly property int growMs: 280        // the card's height as the conversation grows (the demo's #threadWrap)
    readonly property var foldCurve: [0.3, 0.8, 0.3, 1, 1, 1]
    Timer { id: sendHold; interval: p.sendHoldMs }
    // Another conversation came into the card: its entries arrive over a moment, read from its file
    Timer { id: openedHold; interval: 600 }
    Connections {
        target: p.session
        function onSessionIdChanged() { openedHold.restart() }
    }
    function reply() {
        replying = true
        takeKeys()
    }
    Connections {
        target: field.edit
        // Typed into while folded: the field stays out once it has words, even if they're deleted again
        function onTextChanged() { if (field.text !== "") p.replying = true }
    }
    readonly property string keys: Keys.footer({ listenOnly: listenOnly, browsing: browsing, windowed: windowed, card: session.pendingCard,
                                                 busy: session.busy, needs: needs ? AskClaudeReady.missing : "", talked: session.entries.length > 0, copy: copyKey,
                                                 picking: start.picking || startLeaving, up: "" })   // leaving: its keys fade with it

    // The demo's two shadows under each box: a wide soft one and a near one
    component BoxShadow: Item {
        id: sh
        required property Item of
        property real lift: 0
        property real pop: 1
        property real skip: 0             // the box starts this far down its item (the fold's gap above the field)
        visible: p.shadows && of.visible && height > 0
        opacity: of.opacity
        x: of.x; y: col.y + of.y + skip; width: of.width; height: Math.max(0, of.height - skip)
        transform: [Scale { origin.x: sh.width / 2; origin.y: sh.height; xScale: sh.pop; yScale: sh.pop }, Translate { y: sh.lift }]
        RectangularShadow { anchors.fill: parent; radius: p.boxRadius; blur: 28; offset.y: 14; color: Qt.rgba(0, 0, 0, 0.5) }
        RectangularShadow { anchors.fill: parent; radius: p.boxRadius; blur: 6; offset.y: 2; color: Qt.rgba(0, 0, 0, 0.35) }
    }
    BoxShadow { of: card; lift: card.lift; pop: card.pop }
    BoxShadow { of: fold; skip: fold.gap }

    Column {
        id: col
        width: p.width

        // The conversation's card: the conversation, the start or the history, and the keys at its foot
        Rectangle {
            id: card
            visible: p.cardShown
            width: col.width
            radius: p.boxRadius
            color: p.cardColor
            readonly property real bodyH: p.browsing ? history.implicitHeight : p.hasThread ? thread.height : start.implicitHeight
            property real lift: 0
            property real pop: 1
            transform: [Scale { origin.x: card.width / 2; origin.y: card.height; xScale: card.pop; yScale: card.pop }, Translate { y: card.lift }]
            readonly property real footerPart: footer.visible ? p.footerGap + footer.height : 0
            readonly property real fullH: p.pad + bodyH + footerPart + p.pad
            // A conversation's card grows to its content (from nothing, at its first request), as the demo's thread
            // does; the start and the history show at their height. Clipped meanwhile, its newest part in view
            property real grownH: p.hasThread && !thread.empty ? fullH : 0
            // Not for a conversation opened (the history, a window's): it shows as it is (review)
            Behavior on grownH { enabled: thread.expecting || !openedHold.running; NumberAnimation { duration: p.growMs; easing.type: Easing.BezierSpline; easing.bezierCurve: p.foldCurve } }
            height: p.hasThread && !p.browsing ? grownH : fullH
            clip: p.hasThread && !p.browsing
            // Its empty parts drag the whole, as the field's (AskClaudeFieldBox); a click there is the conversation's
            MouseArea {
                anchors.fill: parent
                enabled: !p.windowed
                cursorShape: pressed && moved ? Qt.ClosedHandCursor : Qt.ArrowCursor
                property point from
                property point by
                property bool moved: false
                function scene(m) { return mapToItem(null, m.x, m.y) }
                onPressed: m => { from = scene(m); moved = false }
                onPositionChanged: m => {
                    const q = scene(m)
                    if (!moved && Math.abs(q.x - from.x) + Math.abs(q.y - from.y) <= 3) return
                    moved = true
                    by = Qt.point(q.x - from.x, q.y - from.y)
                    p.dragged(by.x, by.y, false)
                }
                // A click, not a drag, on a folded field's card brings the field back
                onReleased: m => {
                    if (moved) { const q = scene(m); p.dragged(q.x - from.x, q.y - from.y, true) }
                    else if (p.folded) p.reply()
                    moved = false
                }
                onCanceled: { if (moved) p.dragged(by.x, by.y, true); moved = false }
                onDoubleClicked: p.recentred()
            }

            AskClaudeThread {
                id: thread
                visible: p.hasThread && !p.browsing
                x: p.pad
                // At the card's foot, so a card growing shows the newest first
                y: card.height - p.pad - card.footerPart - height
                width: card.width - 2 * x
                maxHeight: Math.max(120, p.maxHeight - fieldBox.height - p.boxGap - 2 * p.pad - p.footerH)
                fontSize: p.threadFontSize
                fadeColor: p.cardColor.a > 0 ? p.cardColor : p.background
                session: p.session
                hint: p.folded
                onTapped: if (p.folded) p.reply()
            }
            AskClaudeStart {
                id: start
                visible: p.startShown && !p.hasThread && !p.browsing
                x: p.pad; y: p.pad
                width: card.width - 2 * x
                // Ask Claude's own: a window's conversation has no history of its own to start from, nor a start
                session: AskClaudeSession
                selColor: p.fieldColor
                onBack: p.takeKeys()
                onTyped: text => field.begin(field.text + text)
                // A suggestion goes alone: what was written and pasted for another request stays in the field for it (review)
                onAsked: text => { if (!p.session.ask(text, false, [])) p.refuse() }
                onRefused: p.refuse()
                onSettings: field.settings()
                // A capture with the window's screenshot as its piece (send-capture --shot): it gathers from the window
                // behind and comes back here as a piece. The card closes first and the capture waits for it to be gone, or
                // its screenshot would have the card over the window, and the window has the keyboard back for a file
                // manager's copy (review); `attach` opens the card again
                onCapture: {
                    p.close()
                    Quickshell.execDetached(["bash", "-c", 'sleep "$1" && exec "$2" "$3"', "_", String(p.captureDelay),
                                             Quickshell.env("HOME") + "/.config/hypr/scripts/send-capture", "--shot"])
                }
                // Done picking (a choice, Esc, ↓ past the last, a letter typed): the field is alone again
                onPickingChanged: if (!picking) p.startOpen = false
            }
            AskClaudeHistory {
                id: history
                visible: p.browsing
                x: p.pad; y: p.pad
                width: card.width - 2 * x
                maxHeight: Math.max(120, p.maxHeight - 2 * p.pad - p.footerH)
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
                opacity: 0.7     // further back than the conversation: they're seldom what you want
                capTint: 0.12    // the caps a little lighter than Kit.Key's 0.08, which the opacity darkens
                capSize: 19
                anchors { right: parent.right; rightMargin: p.pad }
                y: card.height - p.pad - height
                maxWidth: card.width - 2 * p.pad
                // Until you go on (folded, and while it folds after Enter), the card is the demo's, the answer's hint
                // saying how to go on: only a copy's key
                text: p.hasThread && !p.windowed && !p.replying ? p.copyKey : p.keys
            }
        }

        // The field, folded away under a conversation until you go on (folded): its height and opacity, with the gap
        // above it. It stays visible, so the field keeps the keys and a letter typed brings it back
        Item {
            id: fold
            property real open: p.folded ? 0 : 1
            Behavior on open { NumberAnimation { duration: p.foldMs; easing.type: Easing.BezierSpline; easing.bezierCurve: p.foldCurve } }
            visible: !p.browsing
            width: col.width
            height: Math.round((fieldBox.height + gap) * open)
            readonly property int gap: p.cardShown ? p.boxGap : 0
            clip: open < 1
            opacity: p.folded ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: p.foldFadeMs } }

            AskClaudeFieldBox {
                id: fieldBox
                y: fold.gap
                width: col.width
                height: implicitHeight
                color: p.windowed ? Theme.bg : p.cardColor
                look: look
                cli: draftCli
                notice: notice
                session: p.session
                needs: p.needs
                canSend: p.canSend
                draggable: !p.windowed
                dictating: p.dictating
                dictation: p.dictation
                onSend: text => p.send(text)
                onPlus: p.pickFiles()
                onDragged: (dx, dy, done) => p.dragged(dx, dy, done)
                onRecentred: p.recentred()
                // What Hyper Space gathered (askClaude offer, #5156): offered, not attached
                offerText: capture.offered !== "" && !p.needs && !p.windowed ? capture.offerText : ""
                offerGlyph: capture.offerGlyph
                offerMenu: capture.offered !== "" && capture.others().length > 0
                onOfferTaken: { capture.takeOffer(); field.edit.forceActiveFocus() }
                onOfferMenuRequested: anchor => capture.openMenu(-1, anchor)
            }
        }
    }
    readonly property real footerH: footer.visible ? footer.height + footerGap : 0

    // The field's keys and what they do here
    Connections {
        target: field
        // Claude asks about a dictation (#3155): write or dictate the answer
        function onSent(text) { p.send(text) }
        function onNewChat() { if (!p.windowed) { p.session.reset(); field.begin("") } }
        function onHistory() { p.showHistory() }
        // Into a window of its own (#4502), with what was written; Ask Claude is empty again for a new one
        function onDetach(text) {
            if (p.windowed || !AskClaudeSession.detach(text)) { p.refuse(); return }
            field.begin("")
            p.close()
        }
        function onLeaving() { p.close() }
        // In the launcher, which closes Ask Claude as it opens (shell.qml); what was written waits in the field
        function onSettings() { Quickshell.execDetached(["qs", "ipc", "call", "launcher", "openLevel", "askclaudeprefs"]) }
        function onRefused() { p.refuse() }
        function onPaged(dir) { thread.page(dir) }
    }
    Binding {
        target: field
        property: "placeholder"
        value: fieldBox.ghosting ? "" : p.session.look !== "" ? "Answer, or dictate…" : p.session.entries.length ? "Send message…" : "Ask Claude…"
    }
    Component.onCompleted: {
        field.offer = () => capture.takeOffer()
        field.copyElsewhere = () => { if (!thread.copySelection()) return false; p.copied = true; copiedTimer.restart(); return true }
        // ↑ in the empty field: the start opens above it with the keys on its last item, nearest the field
        field.upward = () => {
            if (!p.startable || !start.items.length) return false
            p.startOpen = true
            if (!start.enter()) p.startOpen = false
            return p.startOpen
        }
    }
    readonly property alias pieces: fieldBox.pieces

    // The pieces' draft folder (ask-claude draft), for Tasks' paste in the kit's ClaudePaste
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
    Connections {
        target: fieldBox.pieces
        function onMenuRequested(i, anchor) { capture.openMenu(i, anchor) }
    }
    Connections {
        target: fieldBox.setup
        function onLeaving() { p.close() }
    }
    Connections {
        target: p.session
        // The turn didn't start (an attachment too big, too many): they wait in the field again, before any added since
        function onPiecesReturned(files) { p.pieces.files = files.concat(p.pieces.files) }
        // Nor did it without Claude Code or the tools: the words wait too, after any written there, until they're on
        function onNotReady(text) {
            const before = field.text.trim()
            field.begin(before !== "" ? before + " " + text : text)
        }
    }
    // One still running, or nothing written: the text and the pieces wait in the field
    // Sent, the words fade up out of the field, which folds away a moment later (sendHold)
    function send(text) {
        if (p.session.ask(text, false, p.pieces.files)) {
            p.pieces.files = []
            fieldBox.ghost(text)
            field.begin("")
            replying = false
            sendHold.restart()
        }
        else p.refuse()
    }
    // What hypr/scripts/send-capture gathered in dir (askClaude attach, About this window, #4441): the part that goes by default as a
    // piece, the rest in its menu (AskClaudeCapture). "nothing" when it gathered nothing at all
    AskClaudeCapture {
        id: capture
        pieces: p.pieces
        cli: draftCli
        notice: notice
        look: look
        anchorItem: fieldBox
    }
    function attach(dir) { return capture.attach(dir) }
    // What Hyper Space gathered (askClaude offer, #5156): offered, not attached. "nothing" when there is no offer
    function offer(dir) { return capture.offer(dir) }
    function dropOffer() { capture.dropOffer(); startOpen = false }

    // + : files from the desktop's picker (zenity, as Mail's Attach). Ask Claude steps out of sight meanwhile (picking:
    // the toast is hidden and lets go of the keyboard, which it holds over every window), and comes back as it was, the
    // offer, the words written and the conversation with it, the files picked beside the + (review: closing it lost
    // the offer, and its reopen() could start a new conversation). Closed meanwhile (Hyper Space), the files open it
    // again, as the bottom bar's button's drop does. A picker that didn't run brings it back with the error sound.
    // A window of its own stays: the picker comes over it.
    property bool open: true              // the toast is open (AskClaudeToast.asking); a window always is
    property bool picking: false
    AskClaudePicker {
        id: picker
        onDone: (paths, code) => {
            p.picking = false
            if (!paths.length) {
                if (code !== 0 && code !== 1) p.refuse()     // 1: cancelled; anything else: it didn't work
                if (p.open) p.takeKeys()
                return
            }
            if (p.open) p.dropFiles(paths)
            else p.session.filesDropped(paths)
        }
    }
    function pickFiles() {
        if (picker.running) return
        if (!windowed) picking = true
        picker.pick()
    }

    // Files dropped anywhere on it go with the next request
    DropArea {
        anchors.fill: parent
        keys: ["text/uri-list"]
        onEntered: d => { if (p.browsing || !d.urls.some(u => u.toString().startsWith("file:///"))) d.accepted = false }
        onDropped: d => {
            const paths = d.urls.map(u => decodeURIComponent(u.toString().replace(/^file:\/\//, ""))).filter(f => f.startsWith("/"))
            if (p.dropFiles(paths)) d.acceptProposedAction()
        }
    }
    // The drop, and the bottom bar's button's (AskClaudeToast, #4999): the field takes the keys for the question
    function dropFiles(paths) {
        if (!p.pieces.drop(paths)) return false
        p.takeKeys()
        return true
    }
}

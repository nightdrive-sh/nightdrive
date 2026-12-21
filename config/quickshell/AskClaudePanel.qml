import QtQuick
import Quickshell
import qs.kit as Kit
import "AskClaudeKeys.js" as Keys

// Ask Claude once it is written in (AskClaudeToast.qml, Dashboard #1895), as the demo docs/demos/ask-claude/index.html
// lays it out (#5486): the field in a black box of its own at the foot (AskClaudeFieldBox: the text, +, the pieces as
// chips, the send arrow), and above it, once there is one, the conversation in a card of its own (AskClaudeThread, from
// AskClaudeSession), at its foot only the keys at hand (KeyFooter, AskClaudeKeys.js). A new conversation is the field
// alone; ↑ from the empty field opens your last requests above it (AskClaudeStart, #4945, #5508), and ⌘H the same list
// grown, over a conversation too (browsing, #5611).
// While you dictate, a wave in the field (AskClaudeListening) stands in its place. A long conversation scrolls inside
// its card: the whole stays within maxHeight.
// The pieces that go with the next request sit beside the + (#4440, the kit's ClaudePaste): a picture pasted (⌘V),
// files dropped anywhere on it or picked with +, and what was gathered from a window (attach: send-capture's folder,
// AskClaudeCapture), each with its ×. They wait there while Claude is busy, and go with Enter (ask-claude --attach).
// What Hyper Space found selected in the window waits as an offer beside the + until Tab or a click takes it (offer,
// AskClaudeOffer, #5156).
// The demo's Pop (#5487): Enter fades the words up out of the field (AskClaudeFieldBox.ghost) and folds it away
// (folded); the card grows above it (AskClaudeThread plays the turn's motion). Once answered, "Type to go on · Esc
// closes": a key (the folded field keeps the keys) or a click on the card brings the field back (replying).
// While Claude Code, its sign-in or Nightdrive's tools are missing, AskClaudeSetup is in the field's box (needs, #4568).
// The empty parts drag the whole (dragged, AskClaudeStack keeps the place); a double click centres it (recentred).
// A window's whole content too (AskClaudeWindow, #4502): windowed, its own session, no history, new chat or dragging.
Item {
    id: p
    property int maxHeight: 600
    property bool dictating: false
    property bool listenOnly: false       // opened to listen (#1996): no keys yet, so no footer either
    property var dictation: null          // Dictation, for the listening wave
    readonly property alias field: fieldBox.field
    // ⌘H over a conversation: the list of earlier requests (AskClaudeStart) in the card where the conversation was, the
    // field under it as for ↑ (#3713, one list since #5611). Without a conversation ⌘H opens it as ↑ does (startOpen)
    property bool browsing: false
    property bool windowed: false
    property color cardColor: Theme.bg            // the boxes' (a window's are on its own glass: transparent)
    property color background: "transparent"      // behind the card, for the conversation's fade where the card has none
    readonly property bool shadows: !windowed
    signal close()
    signal dragged(real dx, real dy, bool done)
    signal recentred()

    // Grown, the keys on the newest (#5611). Nothing to list, or a window's (one conversation): the error sound
    function showHistory() {
        if (windowed || needs || listenOnly) { refuse(); return }
        if (!hasThread) {
            startOpen = true
            if (!start.enter(true)) { startOpen = false; refuse() }
            return
        }
        browsing = true
        if (!start.enter(true)) { browsing = false; refuse(); takeKeys() }
    }
    function hideHistory() { browsing = false; takeKeys() }
    // The keys back, to the list or the field (from a card or prompt that had them)
    function takeKeys() { if (browsing) start.forceActiveFocus(); else if (needs) fieldBox.setup.forceActiveFocus(); else field.edit.forceActiveFocus() }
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
    // The start's card pops in and out (AskClaudeCardPop), shown meanwhile (leaving)
    readonly property bool startLeaving: cardPop.leaving
    readonly property bool startShown: starting || startLeaving
    readonly property bool cardShown: browsing || hasThread || startShown
    onStartingChanged: {
        if (starting) { cardPop.come(); start.playIn() }
        else if (!hasThread && !browsing) cardPop.go()
    }
    // A conversation or the history takes the card: as itself, whatever the start's motion was
    onHasThreadChanged: { if (hasThread) cardPop.settle(); else replying = false }
    onBrowsingChanged: if (browsing) { cardPop.settle(); start.playIn() }
    AskClaudeCardPop { id: cardPop; box: card }
    implicitHeight: col.implicitHeight

    // A selection in the conversation (#1904): ⌘C copies it, and the footer says so for a moment once it has
    property bool copied: false
    Timer { id: copiedTimer; interval: 1500; onTriggered: p.copied = false }
    readonly property string copyKey: copied ? "Cmd+C: copied" : thread.selectedText !== "" ? "Cmd+C: copy" : ""
    readonly property bool canSend: !listenOnly && !session.pendingCard && !session.busy && !needs

    // --- The field folded away under a conversation (#5487) ---
    // Until you go on: a key, a click on the card, or what mustn't be lost meanwhile (words, a dictation, what is
    // missing, whose button waits for you, Claude's question about a look). Pieces and an offer don't hold it out (#5584):
    // they wait in the folded field, unchanged, for the next request. A window's field stays: it has no other way in
    property bool replying: false
    readonly property bool folded: hasThread && !windowed && !replying && !browsing && !sendHold.running
                                   && field.text === "" && !needs && !dictating && !listenOnly && session.look === ""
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
    // Something just put in the field by you (a drop, an attach, pieces back from a turn that didn't start) shows it
    function unfold() { if (hasThread && !windowed) replying = true }
    // Ask Claude opening (AskClaudeToast.open, #5508): its field shows at once and at full, unfolded under a conversation
    // too, as it is opened to write in; the fold's motion is the turn's (Pop), not the opening's. settling holds the
    // motion off meanwhile: a conversation gone stale is reset just before, which would otherwise unfold it in 280 ms
    property bool settling: false
    Timer { id: settleHold; interval: 100; onTriggered: p.settling = false }
    function settle() { settling = true; settleHold.restart() }
    function opened() {
        settle()
        if (hasThread && !windowed) replying = true
    }
    Connections {
        target: field.edit
        // Typed into while folded: the field stays out once it has words, even if they're deleted again
        function onTextChanged() { if (field.text !== "") p.replying = true }
    }
    readonly property string keys: Keys.footer({ listenOnly: listenOnly, browsing: browsing, windowed: windowed, card: session.pendingCard,
                                                 busy: session.busy, needs: needs ? AskClaudeReady.missing : "", copy: copyKey })

    // The demo's two shadows under each box
    AskClaudeBoxShadow { of: card; visible: p.shadows && card.visible && height > 0; parentY: col.y; radius: p.boxRadius; lift: card.lift; pop: card.pop }
    AskClaudeBoxShadow { of: fold; visible: p.shadows && fold.visible && height > 0; parentY: col.y; radius: p.boxRadius; skip: fold.gap }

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
            readonly property real bodyH: p.browsing || !p.hasThread ? start.implicitHeight : thread.height
            property real lift: 0
            property real pop: 1
            transform: [Scale { origin.x: card.width / 2; origin.y: card.height; xScale: card.pop; yScale: card.pop }, Translate { y: card.lift }]
            readonly property real footerPart: footer.visible ? p.footerGap + footer.height : 0
            // The start's rows (↑) sit nearer its top and foot, as far from them as their highlight is from its sides
            // (Jari 19.12., #5508): the card is their list alone
            readonly property real padV: start.visible ? p.pad - start.rowPad : p.pad
            readonly property real fullH: padV + bodyH + footerPart + padV
            // A conversation's card grows to its content (from nothing, at its first request), as the demo's thread
            // does; the start and the history show at their height. Clipped meanwhile, its newest part in view
            property real grownH: p.hasThread && !thread.empty ? fullH : 0
            // Not for a conversation opened (the history, a window's): it shows as it is (review)
            Behavior on grownH { enabled: thread.expecting || !openedHold.running; NumberAnimation { duration: p.growMs; easing.type: Easing.BezierSpline; easing.bezierCurve: p.foldCurve } }
            height: p.hasThread && !p.browsing ? grownH : fullH
            clip: p.hasThread && !p.browsing
            // Its empty parts drag the whole, as the field's (AskClaudeFieldBox); a click there on a folded field's
            // card brings the field back
            AskClaudeDragArea {
                anchors.fill: parent
                draggable: !p.windowed
                enabled: !p.windowed
                onDragged: (dx, dy, done) => p.dragged(dx, dy, done)
                onRecentred: p.recentred()
                onLetGo: moved => { if (!moved && p.folded) p.reply() }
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
                visible: p.browsing || (p.startShown && !p.hasThread)
                x: p.pad; y: card.padV
                width: card.width - 2 * x
                // Ask Claude's own: a window's conversation has no history of its own to start from, nor a start
                session: AskClaudeSession
                selColor: p.fieldColor
                fontSize: p.threadFontSize - 2
                maxHeight: Math.max(120, p.maxHeight - fieldBox.height - p.boxGap - 2 * card.padV)
                onBack: p.takeKeys()
                onTyped: text => field.begin(field.text + text)
                onRefused: p.refuse()
                onSettings: field.settings()
                // Done picking (a choice, Esc, ↓ past the last, a letter typed): the field is alone again, or under
                // the conversation the list was over
                onPickingChanged: if (!picking) { p.startOpen = false; p.browsing = false }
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
                // Only what is at hand (AskClaudeKeys.js), folded or not: ⌃C while Claude works, ⌘C with a selection,
                // the history's own keys (review, #5488: a folded field's card showed only the copy's)
                text: p.keys
            }
        }

        // The field, folded away under a conversation until you go on (folded): its height and opacity, with the gap
        // above it. It stays visible, so the field keeps the keys and a letter typed brings it back
        Item {
            id: fold
            property real open: p.folded ? 0 : 1
            Behavior on open { enabled: !p.settling; NumberAnimation { duration: p.foldMs; easing.type: Easing.BezierSpline; easing.bezierCurve: p.foldCurve } }
            width: col.width
            height: Math.round((fieldBox.height + gap) * open)
            readonly property int gap: p.cardShown ? p.boxGap : 0
            clip: open < 1
            opacity: p.folded ? 0 : 1
            Behavior on opacity { enabled: !p.settling; NumberAnimation { duration: p.foldFadeMs } }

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
            if (!p.startable || !AskClaudePrefs.showRecent || !start.items.length) return false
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
        function onPiecesReturned(files) {
            p.pieces.files = files.concat(p.pieces.files)
            p.unfold()
        }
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
    // Attached on purpose (About this window): the field comes out to show it, as a drop does
    function attach(dir) {
        const r = capture.attach(dir)
        if (r === "ok") unfold()
        return r
    }
    // What Hyper Space gathered (askClaude offer, #5156): offered, not attached. "nothing" when there is no offer
    function offer(dir) { return capture.offer(dir) }
    function dropOffer() { capture.dropOffer(); startOpen = false }

    // + : files from the desktop's picker (AskClaudePicker), Ask Claude out of sight meanwhile (picking)
    property bool open: true              // Ask Claude is open (AskClaudeToast.asking); a window always is
    readonly property alias picking: picker.picking
    AskClaudePicker { id: picker; panel: p }
    function pickFiles() { picker.pick() }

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
    // The drop, the picker's, and the bottom bar's button's (AskClaudeToast, #4999): the field takes the keys for the question
    function dropFiles(paths) {
        if (!p.pieces.drop(paths)) return false
        p.unfold()
        p.takeKeys()
        return true
    }
}

import QtQuick
import QtQuick.Window
import Quickshell
import Quickshell.Io
import "kit/Words.js" as Words

// Ask Claude, open or closed, on a surface of its own (AskClaudeStack, #5486): its field at the bottom centre, the
// conversation's card above it (AskClaudePanel). The name is from when it was dictation's toast grown large (Dashboard
// #1895); it no longer is a Toast, and the dictation's own card is DictationToast.qml.
// - Hyper or ⌘⌥ + the dictation key (hypr/scripts/dictate) makes the dictation Claude's (dictating): Ask Claude opens
//   at once, its field with the keys, and a listening wave stands in for the field (AskClaudeListening.qml, #1997)
//   while you speak (#5609; until then it stayed closed and the bottom bar's robot listened). Opened so, the text
//   (draft) is sent as you let go, as a new request of its own without Enter ("say and forget", Dashboard #3122), and
//   the answer comes in the card; Claude busy with an earlier one: the text waits in its field to send once it's done.
//   Already open, the dictation is a reply: the text goes into the field to check before Enter sends it.
// - Esc, or a click beside it, closes it without stopping Claude; what was written stays in the field for next time.
//   While Claude works the robot in the bar says so, and that it has answered; a click on it, or Hyper Space
//   (AskClaudeHotkey.qml, #5508; `ask-claude --toggle` from a shell), opens it again. Without the bottom bar, the top bar's robot has it.
// - A dictated request that ends in an error, or that Claude marked unsure (AskClaudeSession.look, #3155), opens it
//   with the keys instead: what was heard and Claude's question are in the conversation, to answer by writing or by
//   dictating into the field. Not while you dictate into a window: it waits until that's done.
//   qs ipc call askClaude dictating     a dictation to Claude has started: opens it, listening
//   qs ipc call askClaude draft TEXT    its text: sent when the dictation opened it, else into the field (after what
//                                       was there)
//   qs ipc call askClaude cancel        it gave no text: closes it again when the dictation opened it
//   qs ipc call askClaude toggle        opens it with the conversation (a new one after AskClaudeSession.freshAfter),
//                                       or closes it: "ok"
//   qs ipc call askClaude open          opens it, as the notification of a turn that ended does (ask-claude.d/notify.sh)
//   qs ipc call askClaude shown         "open" or "closed": whether that notification is needed
//   qs ipc call askClaude history       opens it on its history (AskClaudeStart.qml, grown), as ⌘H in it does
//   qs ipc call askClaude offer DIR     opens it offering what hypr/scripts/send-capture --offer gathered in DIR
//                                       (Hyper Space, #5156) beside the field's +, attached only once Tab or a click
//                                       takes it (AskClaudeOffer.qml): "ok", or "nothing" when there's nothing to offer
//   qs ipc call askClaude offerOpen DIR the same into the card open now, never opening it: "closed" when it isn't (#5508)
//   qs ipc call askClaude attach DIR    opens it with what send-capture gathered in DIR (About this window) as a piece
//                                       beside the + (#4440, AskClaudeCapture.qml): "ok", or "nothing" when it
//                                       gathered nothing at all
//   qs ipc call askClaude detach        its conversation into a window of its own (AskClaudeWindows, #4502), as ⌘O in it does
Item {
    id: toast
    // What AskClaudeStack reads: shown (it maps), takesKeys (the keyboard and the screen's clicks), and says back
    // drawn (its first frame with the keys is on screen) and outsideClicked (a click beside it)
    // Out of sight while + has the desktop's file picker up (AskClaudePanel.picking), all else kept
    readonly property bool shown: asking && !panel.picking
    readonly property bool takesKeys: shown && !stepAside
    signal outsideClicked()
    signal drawn()
    property bool stepAside: false        // a password prompt or Claude's full card is up: they get the keys

    // --- Tunables ---
    // The demo's field (docs/demos/ask-claude/index.html, #5486), and as the launcher does on a narrow screen (a phone's, a
    // VM's window): edge px from each side (#3274). Its content wraps to it (AskClaudeThread's text,
    // AskClaudeMarkdown's code blocks, the footer's lines).
    readonly property int wideWidth: 600
    readonly property int edge: 12                 // the launcher's
    readonly property int askWidth: Math.min(wideWidth, (Screen.width || wideWidth + 2 * edge) - 2 * edge)
    readonly property real screenShare: 0.6        // the most of the screen's height it grows to before it scrolls,
    readonly property int extraHeight: 100         // and this much more (#3704), within the bars
    readonly property int listenGrace: 3000        // ms the card waits for the text after Voxtype is done

    property bool asking: false           // Ask Claude's size, with its field and conversation
    // A dictation to Claude is on, before its text. sendDictated: it opened Ask Claude, so its text is sent as it comes
    property bool listening: false
    property bool sendDictated: false
    // Closed (Esc, a click beside it) while a dictation was on: its text, when it comes, is dropped, not sent
    property bool dismissed: false
    // A dictated request's answer needs a look (AskClaudeSession.look): the toast opens large as soon as no dictation
    // is typing into a window, which would otherwise type into its field
    property bool lookPending: false
    readonly property bool lookNow: lookPending && !asking && !vt.shown && !listening && AskClaudeSession.look !== ""
    // Later, not in the handler: opening changes what lookNow is bound to (a binding loop)
    onLookNowChanged: if (lookNow) Qt.callLater(() => { if (toast.lookNow) toast.open(panel.field.text) })

    property alias dictation: vt
    // Its own surface (AskClaudeStack, #5486) puts it at the bottom centre of the focused screen and keeps where it was
    // dragged. It draws nothing itself: its field and the conversation's card are black boxes of their own
    // (AskClaudePanel), each with its shadow
    visible: shown
    width: askWidth
    height: asking ? panel.implicitHeight : 0
    signal dragged(real dx, real dy, bool done)
    signal recentred()
    onOutsideClicked: close()
    // A click on it, between its boxes too, isn't one beside it: the stack's catcher is under it
    MouseArea { anchors.fill: parent; enabled: toast.takesKeys }

    Binding { target: AskClaudeSession; property: "toastViewing"; value: toast.takesKeys }
    onTakesKeysChanged: if (takesKeys) panel.takeKeys()   // back from a card that had the keys
    Binding { target: AskClaudeSession; property: "draft"; value: panel.field.text }
    Connections {
        target: AskClaudeSession
        function onAnswered() {
            if (toast.asking) return
            if (AskClaudeSession.look !== "") toast.lookPending = true
        }
        // Sent without the toast (a dictation) and Claude Code or the tools are missing: it opens to say so, the words in
        // its field (the panel puts them there, so after it)
        function onNotReady(text) { Qt.callLater(() => { if (!toast.asking) toast.open(panel.field.text) }) }
        function onShowRequested(text, send) { toast.request(text, send) }
        function onHideRequested() { toast.close() }
        // The bottom bar's button took files (SessionsAsk.qml): they go with the next question, as dropped on the card
        function onFilesDropped(paths) {
            if (!toast.asking) toast.reopen()
            panel.dropFiles(paths)
        }
        function onDeleteBackRequested(word) { if (toast.takesKeys) Words.deleteBack(panel.field.edit, word) }
    }

    Dictation { id: vt }
    // Hyper Space, as Hyprland's global shortcut (#5508): opens at once, then offers what the window has
    AskClaudeHotkey { toast: toast; panel: panel }

    function open(text) {
        panel.settle()
        asking = true
        lookPending = false                 // opened anyway: it needn't open again once closed
        AskClaudeSession.unseen = false
        AskClaudeReady.check()              // what it needs may have come or gone since
        panel.field.begin(text)
        panel.opened()
    }
    // While Claude works the bottom bar's robot says so
    function close() {
        asking = false
        panel.browsing = false              // it opens again on the conversation
        panel.dropOffer()                   // an offer is the window's of that moment: the next open gathers again
        if (listening || sendDictated) dismissed = true
        listening = false
        sendDictated = false
    }
    // Back to the conversation, or a new one when it's been quiet for a while (AskClaudeSession.freshAfter)
    function reopen() {
        const s = AskClaudeSession
        panel.settle()                      // before the reset below unfolds the field: at once, not in motion
        if (s.stale()) { s.reset(); panel.field.begin("") }
        open(panel.field.text)
    }
    function toggle() { if (asking) close(); else reopen() }
    // From the launcher (AskClaudeLevels.qml): a request typed there starts a new conversation, as a search does; while
    // one still runs it waits in the field. Without one to send, the toast just opens.
    function request(text, send) {
        if (!send) { if (!asking) reopen(); return }
        if (AskClaudeSession.busy) { open(text); panel.refuse(); return }
        AskClaudeSession.reset()
        open("")
        AskClaudeSession.ask(text)
    }

    // A dictation to Claude starts. Closed, it opens as Hyper Space does, its field listening (#5609), and the text
    // will be sent without a look at it (#3122); open, it listens on and the text waits in the field
    function listen() {
        dismissed = false
        sendDictated = !asking
        if (sendDictated) reopen()
        listening = true
    }
    // It gave no text (dictate's cancel): opened for it, Ask Claude closes again; else it stays as it was
    function cancel() {
        listening = false
        if (sendDictated) close()
        dismissed = false
    }
    // A dictation's text. Sent at once as a request of its own (#3122) when the dictation opened Ask Claude; else into
    // the field after what was written there, to check before Enter. Its call lost (listening never set) while closed:
    // sent too, after opening, so the words aren't lost. Closed by the user meanwhile (dismissed): dropped.
    function draft(text) {
        const sendIt = sendDictated || !asking
        listening = false
        sendDictated = false
        if (dismissed) { dismissed = false; return }
        if (sendIt) { send(text); return }
        const before = panel.field.text.trim()
        panel.field.begin(before !== "" ? before + " " + text : text)
    }
    // Say and forget: a new conversation, its answer in the card. What was written in the field stays there. While an
    // earlier request still runs nothing can be sent, so the text goes into the field, with the error sound (as the
    // launcher's request does).
    function send(text) {
        lookPending = false
        if (AskClaudeSession.busy) { open(text); panel.refuse(); return }
        if (!asking) reopen()
        AskClaudeSession.reset()
        AskClaudeSession.ask(text, true)
    }

    // Voxtype is done (or never started) but the text hasn't come (dictate gave up, or its cancel was lost): don't
    // listen forever
    Timer {
        interval: toast.listenGrace
        running: toast.listening && !vt.busy
        // Only the wave stops: a text that comes later is still sent (sendDictated stays), and Ask Claude stays open
        onTriggered: toast.listening = false
    }

    AskClaudePanel {
        id: panel
        visible: toast.asking
        // By its foot: as the card grows upwards, the field and the newest lines show first
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter }
        width: toast.askWidth
        maxHeight: Math.min(Math.round((Screen.height || 900) * toast.screenShare) + toast.extraHeight,
                            (Screen.height || 900) - 3 * Theme.barHeight)
        dictating: toast.asking && (vt.shown || toast.listening)
        dictation: vt
        open: toast.asking
        onClose: toast.close()
        onDragged: (dx, dy, done) => toast.dragged(dx, dy, done)
        onRecentred: toast.recentred()
    }

    IpcHandler {
        target: "askClaude"
        function dictating(): void { toast.listen() }
        function draft(text: string): void { toast.draft(text) }
        function cancel(): void { toast.cancel() }
        function toggle(): string { toast.toggle(); return "ok" }
        // ⌘W while a layer has the keyboard (hypr/bindings.lua, #5233): closes the toast when it is the one with the
        // keys, "ok"; else "no", and the bind tries the launcher and the menus, never the window under them
        function closeKeys(): string {
            if (!toast.takesKeys) return "no"
            toast.close()
            return "ok"
        }
        // A request from an app (Logs' Inspect with Claude, #4433): a new conversation in the open toast, as the
        // launcher's. "busy" while one runs: the toast opens with the text in its field, to send once it is done
        function ask(text: string): string {
            const busy = AskClaudeSession.busy
            toast.request(text, true)
            return busy ? "busy" : "ok"
        }
        function open(): string { if (!toast.asking) toast.reopen(); return "ok" }
        function shown(): string { return toast.asking ? "open" : "closed" }
        // Its history in the card, as ⌘H in the field (#3713): "ok"
        function attach(dir: string): string {
            if (!toast.asking) toast.reopen()
            return panel.attach(dir)
        }
        // `ask-claude --toggle --offer` from a shell (Hyper Space itself is AskClaudeHotkey's): what send-capture gathered
        // there, offered above the field
        function offer(dir: string): string {
            if (!toast.asking) toast.reopen()
            return panel.offer(dir)
        }
        // The same into a card already open (send-capture opens it first, #5508): "closed" when it was closed meanwhile
        // (Esc, a second Hyper Space), which the offer coming later mustn't undo (review)
        function offerOpen(dir: string): string { return toast.asking ? panel.offer(dir) : "closed" }
        function history(): string { if (!toast.asking) toast.reopen(); panel.showHistory(); return "ok" }
        // ⌘O in the field (#4502): the conversation into a window of its own, the toast empty again. "nothing" without one
        function detach(): string {
            if (!AskClaudeSession.detach(panel.field.text)) return "nothing"
            panel.field.begin("")
            toast.close()
            return "ok"
        }
        // For the top bar's robot (topbar/scripts/status askclaude): "bar" while the sessions bar's button has it
        // (SessionsAsk.qml), else open, busy, unseen (an answer not looked at) or idle
        function state(): string {
            const s = AskClaudeSession
            return s.barButtonX >= 0 ? "bar" : toast.asking ? "open" : s.busy ? "busy" : s.unseen ? "unseen" : "idle"
        }
        // The notification's Undo (#3157), for a key or a test: "ok", or "nothing" when the last turn left nothing to undo
        function undo(): string {
            if (!AskClaudeSession.undoable) return "nothing"
            AskClaudeSession.undoTurn()
            return "ok"
        }
    }
}

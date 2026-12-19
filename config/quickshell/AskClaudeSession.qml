pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Ask Claude's toast's conversation (Dashboard #1895), one at a time: an AskClaudeConversation, whose properties and
// functions this passes on, so the toast, the launcher's rows and the sessions bar's button read it here as they always
// have. Its own are the toast's: whether it is in view, the launcher's requests to it, and the conversation coming back
// after Quickshell's restart (ask-claude --current).
// A conversation moves to a window of its own with detach() (⌘O in the field, #4502): the toast is empty again for a
// new one, and the window (AskClaudeWindow, kept by AskClaudeWindows) goes on with the same Claude session.
Singleton {
    id: s

    AskClaudeConversation { id: conv; card: s.card; viewing: s.toastViewing }
    readonly property alias conversation: conv
    readonly property alias freshAfter: conv.freshAfter
    readonly property alias script: conv.script
    readonly property alias stateDir: conv.stateDir
    readonly property alias thinkingGlyph: conv.thinkingGlyph
    readonly property alias entries: conv.entries
    readonly property alias live: conv.live
    readonly property alias sessionId: conv.sessionId
    readonly property alias busy: conv.busy
    readonly property alias dictated: conv.dictated
    readonly property alias look: conv.look
    readonly property alias turnAt: conv.turnAt
    readonly property alias starting: conv.starting
    readonly property alias pending: conv.pending
    readonly property alias pendingFiles: conv.pendingFiles
    readonly property alias cards: conv.cards
    readonly property alias saved: conv.saved
    readonly property alias filesDir: conv.filesDir
    property alias unseen: conv.unseen   // an answer came while the toast was closed (the launcher's row says so)
    property alias lastAt: conv.lastAt
    readonly property alias pendingCard: conv.pendingCard
    readonly property alias changesInPlace: conv.changesInPlace
    readonly property alias undoState: conv.undoState
    readonly property alias undoNote: conv.undoNote
    readonly property alias undoable: conv.undoable
    signal answered()
    signal undoFinished()
    signal piecesReturned(var files)
    signal notReady(string text)
    Connections {
        target: conv
        function onAnswered() { s.answered() }
        function onUndoFinished() { s.undoFinished() }
        function onPiecesReturned(files) { s.piecesReturned(files) }
        function onNotReady(text) { s.notReady(text) }
    }
    function ask(text, dictated, files) { return conv.ask(text, dictated, files) }
    function stale() { return conv.stale() }
    function open(id) { return conv.open(id) }
    function stop() { conv.stop() }
    function reset() { conv.reset() }
    function save(file) { conv.save(file) }
    function undoTurn() { conv.undoTurn() }

    // Ask Claude's toast (AskClaudeToast.qml) shows the conversation; the launcher's row and keys (AskClaudeLevels.qml)
    // ask it to through these, as neither knows the other
    signal showRequested(string text, bool send)   // open it: send text as a new request, or leave it in the field
    signal hideRequested()
    signal filesDropped(var paths)                 // files dropped on the bottom bar's button: open, attached (#4999)
    signal deleteBackRequested(bool word)          // ⌘⌫ / ⌥⌫ over it, which Hyprland takes (Launcher.qml's IPC)
    property string draft: ""            // what the toast's field has, for ⌘Enter's terminal (Launcher.qml's IPC)
    // The toast shows the conversation now: Claude's confirmation card comes into it, a short one (ClaudeConfirm.qml
    // decides, and sets card); the toast shows it while pendingCard and answers through card.decide()
    property bool toastViewing: false
    // The sessions bar's Ask Claude button (SessionsAsk.qml, #3704): its centre's x on its screen, -1 without the bar
    // (then the top bar's robot and dictation's own card show Claude's state)
    property real barButtonX: -1
    // A dictation to Ask Claude is listening (AskClaudeToast.listenOnly), and its Dictation, for the button's meter
    property bool listening: false
    property var dictation: null
    property string barButtonScreen: ""
    readonly property bool viewing: toastViewing
    property var card: null              // set by ClaudeConfirm as it is made, cleared as it is destroyed (a reload)

    // The conversations in windows of their own (#4502)
    AskClaudeWindows { id: windows }
    readonly property alias windows: windows
    // The toast's conversation into a window of its own, with what was written (text): false when there is none yet.
    // Its turn goes on, and a card of Claude's shown in the toast becomes the full card until the window is in view
    function detach(text) {
        const id = conv.sessionId
        if (id === "") return false
        if (card && card.inlineTo === conv) card.uninline()
        conv.reset(true)
        // No longer the toast's: it may start another at once, and won't take this one back after a restart
        Quickshell.execDetached([conv.script, "--detach", id])
        windows.open(id, text)
        return true
    }
    // The history's choice: brought forward when a window has it, else back into the toast
    function openAnywhere(id) {
        if (windows.raise(id)) return true
        return conv.open(id)
    }
    // Where Claude's card for a short request shows (ClaudeConfirm.show): in the conversation whose turn asked, when it
    // is in view; a request from elsewhere (a terminal's Claude) in the toast while it is in view. null: the full card
    function inlineTarget(req) {
        const w = req && req.conversation ? windows.find(req.conversation) : null
        if (w) return w.conversation.viewing ? w.conversation : null
        return toastViewing ? conv : null
    }

    // After Quickshell's restart: the conversation that runs, or a recent one, comes back as it was, unless it has a
    // window of its own (AskClaudeWindows opens that again)
    Process {
        id: current
        command: [conv.script, "--current"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: {
                let r = {}
                try { r = JSON.parse(text) } catch (e) {}
                if (!r.id || conv.sessionId !== "" || windows.kept(r.id)) return
                if (r.running || Date.now() - r.last < conv.freshAfter) { conv.watch(r.id); conv.lastAt = r.last }
            }
        }
    }
}

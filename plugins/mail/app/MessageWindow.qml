import QtQuick
import Quickshell
import qs.kit
import "kit/SharedKeys.js" as Shared

// A message window: the thread, with the reading keys and replies of its own. Esc or ⌘W closes it. Apart from
// shell.qml, which opens one for a double click or Enter in the list (win.openWindow).
FloatingWindow {
    id: mw
    AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
    required property var win
    required property var ops           // Actions.qml
    property var msgs: []
    property string threadId: ""        // notmuch's thread id, for reading it again
    property int htmlMode: win.settings.view
    property bool opening: win.settings.composeFloats
    title: msgs.length ? msgs[0].subject || "(no subject)" : "Message"
    implicitWidth: 820
    implicitHeight: 900
    minimumSize: opening ? Qt.size(implicitWidth, implicitHeight) : Qt.size(360, 300)
    // Freed, the maximum is Qt's own "none" (QWINDOWSIZE_MAX): a 0×0 maximum isn't taken as none but leaves the
    // opening size as the maximum, so Hyprland couldn't resize the window from its edges or with ⌘-drag (#3592).
    maximumSize: opening ? Qt.size(implicitWidth, implicitHeight) : Qt.size(16777215, 16777215)
    Timer { running: true; interval: 400; onTriggered: mw.opening = false }
    color: win.look.bg
    visible: true
    onClosed: destroy()

    // A message a sync brought, or a reply sent, shows here too (#3615): after each of the main window's reloads the
    // thread's messages are counted, and read again when the count has changed (a count is cheaper than a show every
    // 30 s). What came in is marked read as in the main window (SeenOnShow.qml).
    property int known: -1
    function count(done) {
        win.mailer.run(["count", "--output=messages", "thread:" + threadId], t => done(parseInt(t) || 0))
    }
    function update() {
        if (!threadId) return
        count(n => {
            // 0: indexing has joined the thread to another under a new id; what is on show stays
            if (n === 0 || n === known) return
            known = n
            win.mailer.show(threadId, m => {
                if (!m.length || !thread.holds(m)) return
                const was = mw.msgs
                mw.msgs = m
                seen.arrived(was, m)
            })
        })
    }
    Component.onCompleted: if (threadId) count(n => known = n)
    Connections { target: mw.win; function onReloaded() { mw.update() } }
    SeenOnShow { id: seen; nm: win.mailer; shown: thread.visible && thread.Window.active; onMarked: win.reload(true) }

    function scroll(dy) { thread.cancelFlick(); thread.contentY = Math.max(0, Math.min(thread.contentHeight - thread.height, thread.contentY + dy)) }

    Thread {
        id: thread
        anchors.fill: parent
        app: win; c: app.look; nm: app.mailer
        messages: mw.msgs
        htmlMode: mw.htmlMode
        onCycleHtml: mw.htmlMode = (mw.htmlMode + 1) % 3
        onOpenBrowser: win.openBrowser(mw.msgs)
        onResumeDraft: draftId => win.compose("resume", mw.msgs, { id: draftId })
        onTrashDraft: draftId => ops.trashDraft(draftId, () => mw.msgs = mw.msgs.filter(m => m.id !== draftId))
        actions: ops.windowActions
        onAct: id => ops.act(id, mw.msgs)
        onSource: m => source.show([m])
        onNoteFinished: forceActiveFocus()
        focus: true
        Keys.onPressed: e => {
            const k = e.key
            keys.pressed(e)             // ? and Ctrl+? show and hide the keys
            if (k === Qt.Key_Question) {}
            else if (thread.pick.pressed(e)) {}
            else if (thread.isCopy(e)) thread.copy()
            else if (k === Qt.Key_Escape) mw.visible = false
            else if (k === Qt.Key_Down) mw.scroll(win.arrowStep)
            else if (k === Qt.Key_Up) mw.scroll(-win.arrowStep)
            else if (k === Qt.Key_Space) mw.scroll((e.modifiers & Qt.ShiftModifier ? -1 : 1) * (thread.height - 80))
            else if (k === Qt.Key_H && e.modifiers & Qt.ShiftModifier) win.openBrowser(mw.msgs)
            else if (k === Qt.Key_T) mw.htmlMode = (mw.htmlMode + 1) % 3
            else if (k === Qt.Key_Period && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) thread.toggleQuotes()
            else if (k === Qt.Key_R) win.compose(e.modifiers & Qt.ShiftModifier ? "reply" : "all", mw.msgs)
            else if (k === Qt.Key_F) win.compose("forward", mw.msgs)
            else return
            e.accepted = true
        }
    }
    Shortcut { sequences: ["Meta+Shift+C", "Ctrl+Shift+C"]; onActivated: win.compose("claude", mw.msgs) }
    Shortcut { sequence: "Ctrl+Z"; onActivated: ops.undo() }      // a note deleted here comes back
    Shortcut { sequences: ["Ctrl+Alt+U", "Meta+Alt+U"]; onActivated: source.show(mw.msgs) }     // as in Mail's window
    // What is said of what was done here (a note not saved) shows here, not only in the main window behind
    AppToast { id: toast; c: win.look }
    Connections { target: mw.win; function onSaid(text, opts) { if (thread.Window.active) toast.show(text, opts) } }
    SourcePanel { id: source; win: mw.win; behind: thread; returnFocus: thread }
    KeySheet {
        id: keys
        c: win.look
        groups: [
            { title: "Read", keys: [Shared.like("move", "↑ ↓", "Scroll"), ["Space ⇧Space", "Page down, up"], ["t", "HTML or text"], [".", "Show or hide earlier messages quoted in a reply"], ["⇧H", "HTML in the browser"], ["⌘⌥U", "The message's source, all its headers"], Shared.like("close", "Esc  ⌘W", "Close the window")] },
            { title: "Write", keys: [["r", "Reply to all"], ["⇧R", "Reply to the sender only"], ["f", "Forward"], ["⌘⇧C", "Reply with Claude"]] },
            { title: "Notes", keys: win.noteHelp.concat([Shared.line("undo")]) }
        ]
    }
    onVisibleChanged: if (!visible) destroy()
}

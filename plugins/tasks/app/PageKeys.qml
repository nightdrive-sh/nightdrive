import QtQuick
import qs.kit

// What the keys do on a task's page (#5691), for the AppKeys of both windows that show one: the main window's (TaskKeys)
// and a task's own (TaskWindow). does and own are AppKeys': the shared keys' meanings, and the page's keys beside them.
QtObject {
    id: root
    required property var app           // the window: openTask, askAbout(), editNote(), editDue(), pickKind() …
    required property var page          // TaskPage
    required property var edits         // TaskEdits
    required property var runs          // TaskRuns
    required property var clip          // CutTasks
    // The task the keys act on. The main window's is the list's picked one while no page is open
    property var task: () => app.openTask
    property var leave: esc => {}       // back from the page: Esc, else ← h ⌫ (esc false)
    property var finished: () => {}     // Ctrl+D marked it done: the page has nothing more to show
    readonly property string pass: "pass"               // AppKeys.pass

    // ⏎ is the strong button (Do task, Continue, Go to session or Stop; none while Claude asks, #4056); → l go on to
    // Claude's question's buttons, else its field (#3947). With a task inside picked all of them open it (#4165)
    function open(t) {
        if (page.amongInner("openPicked")) return
        if (t === "⏎") runs.enterKey()
        else if (t !== "o") page.focusForward()
        else return pass
    }

    // In the list too: what is done to the task itself
    readonly property var taskDoes: ({
        rename: () => edits.rename(task()),
        // ⌘C: the text selected in the thread or the note, with none the task's number, as c (#3936)
        copy: (rows, t) => { if (t === "c" || !AppSelection.copy()) edits.copyNumber(task()) }
    })
    readonly property var taskOwn: ({
        "⇧C": () => edits.copyNote(task()),             // y was it, but c copies across the apps (#4097)
        "⇧T": () => runs.terminal(task()),
        e: () => app.editNote(task()),
        w: () => app.editDue(task()), "⇧W": () => app.editDueAll(task()),
        "!": () => edits.togglePriority(task()),
        b: () => app.pickKind(task()),                  // its type: bug, feature, idea (#3898)
        z: () => edits.later(task())
    })

    readonly property var does: Object.assign({}, taskDoes, {
        // ↓ ↑ j k among the tasks inside, while Claude asks its card's buttons first (#5392)
        move: d => page.step(d) ? undefined : pass,
        select: () => {},                               // nothing is marked here, ⇧ ↑ ↓ too do nothing
        open: (row, i, t) => open(t),
        back: () => leave(false),
        close: () => { if (!page.amongInner("letGo")) leave(true) },
        // ⇧Tab: the note or Claude, the keys into it (#5159)
        panes: t => t === "⇧Tab" ? page.swapPane() : pass,
        cut: () => clip.cut(task()),                    // to go into another project or task (#4125)
        // v p: the cut tasks inside this one; ⌘V: the clipboard's files or picture as its attachments (#5570)
        paste: t => t === "v" || t === "p" ? clip.paste() : page.pasteFiles(),
        "delete": () => edits.trash(task())
    })
    readonly property var own: Object.assign({}, taskOwn, {
        "⌫": () => leave(false),
        // The picked task inside's Do task, as ⇧⏎ in the list (#4461)
        "⇧⏎": () => { if (!page.amongInner("startPicked")) runs.enterKey() },
        "⇧P": () => runs.start("plan"),                 // p is to paste, as in Files (#4097)
        m: () => page.focusMessage(), i: () => page.focusMessage(),
        t: () => runs.tryIt(),                          // its worktree's change beside the live one (#3913)
        a: () => app.askAbout(task()),                  // a ready question to Claude (#3918)
        Space: () => page.toggleNote(),                 // a long note whole, or folded again (#4086)
        "⇧N": () => edits.add(task().id, "", ""),       // as its "Add a task inside" (Jari, #3897)
        // As the Done button, which closes the page: ⌘D is the desktop's Drawer, so the key is Ctrl (#4097)
        "Ctrl D": () => { const t = task(); edits.finish(t, () => { if (!t.done) finished() }) },
        "Ctrl ⇧D": () => edits.acknowledge(task()),     // Seen (#4941)
        "⌘Del": () => edits.trash(task())
    })

    // Whether the focus is in keyRoot, the window's content: a question or a menu beside it (the manager's End session, a
    // link's menu) has the keys else, and a ⌘ Shortcut, which works from anywhere, would trash the task behind it
    function within(keyRoot) {
        for (let i = page.Window.activeFocusItem; i; i = i.parent) if (i === keyRoot) return true
        return false
    }

    // An AppKeys' does with what its keys do from a message field, which come there too when the field leaves them (#4045):
    // Esc gives the keys back, ⇧Tab goes over to the note (#5159), and Tab is spent. And ⌘ with a key is a Shortcut, which
    // leaves the key sheet up: it closes as with any other key
    function guarded(does, sheet) {
        const typing = () => TextKeys.typing(page.Window.activeFocusItem), out = {}
        for (const id in does) out[id] = (...a) => { sheet.shown = false; return does[id](...a) }
        out.close = (...a) => typing() ? app.keysBack() : does.close ? does.close(...a) : pass
        out.panes = (...a) => {
            if (!typing()) return does.panes(...a)
            if (a[a.length - 1] === "⇧Tab" && app.openTask && page.messaging) page.swapPane()
        }
        return out
    }
}

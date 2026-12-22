import QtQuick
import qs.kit

// A message window's keys (MessageWindow.qml): the shared ones from the kit's AppKeys (#5690), here only what they do. It has
// no list and no sidebar: ↑ ↓ scroll the thread, w b go through its messages and notes, and Esc closes the window.
AppKeys {
    id: root
    required property var mw
    required property var thread        // Thread.qml
    required property var ops           // Actions.qml
    readonly property var win: mw.win
    readonly property var pick: thread.pick     // the message or note the keys are on (ThreadPick.qml, #5670)

    app: "mail"
    marks: false
    sheetTakes: false                       // with the sheet up a key does its own thing too
    ownRepeats: ["w", "b", "⌥↑", "⌥↓"]
    // An open menu has the keys in a text of its own. ⌘⌫ and ⌘C are Shortcuts, which it doesn't keep from the note under it
    readonly property bool inText: { const i = thread.Window.activeFocusItem; return !!i && i.cursorPosition !== undefined }
    does: Object.assign({
        open: (row, i, t) => { if (t !== "⏎" || pick.note === "") return pass; pick.write(pick.message, pick.note) },
        close: () => { if (pick.message !== "") pick.clear(); else mw.visible = false },
        undo: () => ops.undo(),             // a note deleted here comes back
        // Nothing is marked here: ⇧ held changes nothing of ↑ ↓, nor does Ctrl
        select: t => t.startsWith("⇧") ? scroll(t === "⇧↑" ? -1 : 1) : quiet(),
        stepView: d => scroll(d),
        quit: () => {}                      // Mail's own window has it: the kit's would leave a message unsent
    }, inText ? {} : {
        "delete": () => { quiet(); if (pick.note !== "") pick.remove(pick.note) },
        copy: (rows, t) => { if (t === "c") return pass; quiet(); thread.copy() }       // ⌘C alone, the text selected
    })
    own: ({
        "↑": () => scroll(-1), "↓": () => scroll(1), "⌥↑": () => scroll(-1), "⌥↓": () => scroll(1),
        Space: () => page(1), "⇧Space": () => page(-1),
        "⌫": () => act("delete", "⌫"),
        w: () => pick.step(1), b: () => pick.step(-1), i: () => pick.write(),
        t: () => html(), "⇧T": () => html(),
        "⇧H": () => win.openBrowser(mw.msgs),
        ".": () => thread.toggleQuotes(),
        r: () => win.compose("all", mw.msgs), "⇧R": () => win.compose("reply", mw.msgs),
        f: () => win.compose("forward", mw.msgs), "⇧F": () => win.compose("forward", mw.msgs)
    })
    // ⌘C comes as Ctrl+Insert (hypr/bindings.lua: copy in every app); Ctrl+C itself is the kit's
    Shortcut { sequences: ["Ctrl+Ins"]; enabled: root.enabled && !root.inText; onActivated: root.act("copy", "") }

    // ⌘ + a key is a Shortcut, which leaves the key sheet up
    function quiet() { if (sheet.shown) sheet.shown = false }
    function scroll(d) { mw.scroll(d * win.arrowStep) }
    function page(d) { mw.scroll(d * (thread.height - 80)) }
    function html() { mw.htmlMode = (mw.htmlMode + 1) % 3 }
}

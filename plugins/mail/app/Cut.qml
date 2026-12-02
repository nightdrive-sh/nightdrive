import QtQuick

// x and p (#4126), as Files' cut and paste: x cuts the open thread (or the picked ones), p in another folder moves them
// there. The move is m's and a drag's (Actions.moveInto): into your own folder it sorts the sender there too, back to
// the inbox from one it ends that, and ⌘Z takes it back. Nothing moves at x, so a cut costs nothing; Esc lets it go.
// Apart from Actions.qml, which does the moving, and ListKeys.qml, whose keys call in here.
QtObject {
    id: cut
    required property var win
    required property var ops           // Actions.qml
    // The cut threads, each a copy carrying the folder it was cut from (cutFrom): the list they came from is gone once
    // another folder shows, and Actions.homeOf reads it there
    property var threads: []
    property string account: ""         // folders are each account's own: a cut pastes in its own account only
    readonly property var ids: threads.map(t => t.thread)
    function has(t) { return ids.indexOf(t.thread) >= 0 }

    function take() {
        const ts = win.targets()
        if (!ts.length) return
        threads = ts.map(t => Object.assign({}, t, { cutFrom: win.homeOf(t) }))
        account = win.account.id
        const n = ts.length
        win.say("Cut " + (n === 1 ? "1 thread" : n + " threads") + " — p in a folder moves " + (n === 1 ? "it" : "them"))
    }
    function clear() { threads = []; account = "" }

    function paste() {
        if (!threads.length) { win.say("Nothing cut: x cuts the thread"); return }
        if (account !== win.account.id) { win.say("What you cut is in another account"); return }
        // A search of all folders shows no one folder to move into
        if (win.searcher.wide) { win.say("Pick a folder to move them into"); return }
        const i = win.folder, f = win.folders[i]
        // As a drag: Inbox, Archive, Spam, Trash and your own folders take mail; Sent and Drafts hold what you wrote
        if (!f.own && ["INBOX", "Archive", "Spam", "Trash"].indexOf(f.dir) < 0) { win.say("Mail can't be moved into " + f.name); return }
        const ts = threads.filter(t => t.cutFrom !== i)
        if (!ts.length) { win.say((threads.length === 1 ? "It is" : "They are") + " in " + f.name + " already"); return }
        clear()
        ops.moveInto(i, ts)
    }
}

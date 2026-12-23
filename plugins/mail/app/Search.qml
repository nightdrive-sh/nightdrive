import QtQuick

// What the search (/ or ⌘F) looks in, and where each thread it found is (#3655). By default it looks in the whole
// account shown, every folder but Spam and Trash (their mail is what you didn't want); ⌥F, or the switch under the
// search, keeps it to the folder picked, as before, which is also how Spam and Trash are searched. Picking a folder
// clears the search and sets it back to all folders.
//
// Each thread found in all folders gets home: the folder (its dir) its matched messages are in, which
// the list shows by the subject and which the keys act on (Actions.qml), as if that folder were picked. Apart from
// shell.qml, which holds the rest of the window's state.
QtObject {
    id: finder
    required property var win
    readonly property var nm: win.mailer

    readonly property string text: win.search ? win.search.text.trim() : ""
    readonly property bool on: text !== ""
    property bool all: true             // the scope: the account's folders, or only the one picked
    readonly property bool wide: on && all
    onOnChanged: if (!on) all = true

    // The folders all folders means, and which one a thread found in several shows as: a received message in the inbox
    // or Archive before your reply to it in Sent. Their queries together hold every one of Mail's folders but Spam and
    // Trash, so a message in a folder of the server's that Mail doesn't show isn't found either.
    // Your own folders (#3733) come last: their mail is in none of the others.
    readonly property var homes: ["INBOX", "Archive", "Drafts", "Sent"].map(d => win.folders.findIndex(f => f.dir === d))
        .concat(win.folders.map((f, i) => f.own ? i : -1).filter(i => i >= 0))

    // A word of your own notes finds the message it is on too (NoteBook.qml, #5670)
    function scope() {
        return wide ? "(" + homes.map(i => win.folderQuery(i)).join(" or ") + ")" : win.folderQuery(win.folder)
    }
    function query() { return on ? "(" + scope() + ") and (" + win.notes.query(text) + ")" : win.folderQuery(win.folder) }

    function toggle() {
        if (!on) return
        all = !all
        win.searchAgain()
    }
    // ⌥F with a Mac layout's level-3 ⌥ (kit/AppOption.qml), which the window's Alt+F never sees: from the search field
    // (ThreadList.qml); the list's keys have their own (MailKeys.qml). True when it took the key
    function optionKey(e) {
        if (!on || !win.option.level3(e) || win.option.key(e) !== Qt.Key_F) return false
        toggle()
        e.accepted = true
        return true
    }

    // The threads of query(), each with its home: the folder's name, as the folder picked and the scope may have changed
    // by the time a key acts on it. null when notmuch couldn't answer. In a wide search, one count per folder (4 more notmuch runs,
    // each only the threads' ids), so a list of hundreds costs the same as one of ten. A thread none of them names (a sync
    // moved it in between) keeps the folder picked: the next reload puts it right.
    function threads(done) {
        // As they are now: the answer is this query's, whatever is picked when it comes
        const q = query(), many = wide, where = homes, dirs = win.folders.map(f => f.dir), here = dirs[win.folder]
        const terms = win.folders.map((f, i) => win.folderQuery(i))
        nm.search(q, list => {
            if (!list) { done(null); return }
            if (!many || !list.length) { for (const t of list) t.home = here; done(list); return }
            const found = {}
            let left = where.length
            for (const i of where) {
                const f = i
                nm.json(["search", "--format=json", "--output=threads", "(" + q + ") and " + terms[f]], JSON.parse, null, ids => {
                    if (!ids) win.mailReading.missed()
                    found[f] = ids || []
                    if (--left) return
                    for (const t of list) {
                        const h = where.find(n => found[n].indexOf(t.thread) >= 0)
                        t.home = h === undefined ? here : dirs[h]
                    }
                    done(list)
                })
            }
        })
    }

    // The folder a thread in the list is in, by its index now; the one picked if its own has gone or been renamed
    function homeOf(t) {
        const i = t ? win.folders.findIndex(f => f.dir === t.home) : -1
        return i >= 0 ? i : win.folder
    }
}

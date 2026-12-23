import QtQuick
import qs.kit

// ⌘K (#5820): the account's folders as the sidebar has them, its own under a line, each with its count; then the other
// accounts' inboxes. 1–9 stop at nine, and another account's is otherwise its icon at the foot.
AppGoTo {
    id: root
    required property var win
    placeholder: "Go to a folder"
    places: () => {
        const folders = win.folders.map((f, i) => {
            const n = (f.all ? win.allCounts[i] : win.unreadCounts[i]) || 0
            return { text: f.name, glyph: f.glyph, detail: n ? String(n) : "", folder: i, dir: f.dir, line: i > 0 && !!f.own && !win.folders[i - 1].own }
        })
        return folders.concat(win.accounts.map((a, i) => {
            const n = win.inboxUnread[a.id] || 0
            return { text: "Inbox, " + (a.address || a.name || a.id), glyph: "inbox", detail: n ? String(n) : "", account: a.id, at: i, section: "Other accounts" }
        }).filter(r => r.at !== win.acct))
    }
    onPicked: place => {
        win.roomForLists()                  // Claude over them, in a narrow window
        win.readerOpen = false              // one pane: the folder's list, not the thread open from another
        // By name: a sync may have changed the rows while the menu was open
        if (place.account !== undefined) win.pickAccount(win.accounts.findIndex(a => a.id === place.account))
        else { const i = win.folders.findIndex(f => f.dir === place.dir); if (i >= 0) win.pickFolder(i) }
    }
}

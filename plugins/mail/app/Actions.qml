import QtQuick

// What Mail does to threads: move them (archive, delete, spam, a drag onto a folder), delete them for good, read and
// unread, and take a step back with ⌘Z. Apart from shell.qml so the window's file holds its state and layout, and this
// the acting on it; the list's keys, the reading pane's buttons and the message windows call in here.
QtObject {
    id: ops
    required property var win
    required property Item sidebar      // FolderSidebar: which folder lies under a dragged thread
    required property Item outDrag      // OutDrag.qml: the threads as text, once the drag leaves the window
    readonly property var nm: win.mailer
    readonly property var folders: win.folders
    readonly property var sorter: win.sorter    // Sorting.qml: your own folders and their rules

    // What is done goes through one queue, with ⌘Z's steps (Steps.qml)
    readonly property Steps steps: Steps { win: ops.win; onWorkingChanged: if (!working) ops.idle() }
    signal idle()

    // The folder a thread is in: the one its list was read from, or in a search of all folders the one it was found in
    // (Search.qml). What the keys and buttons do follows it: a thread found in Archive has no Archive button.
    function homeOf(t) { return win.homeOf(t) }
    function dirOf(t) { return folders[homeOf(t)].dir }
    // The open thread's (or the first picked one's), for the buttons and d ! in Trash and Spam
    function hereDir() { const ts = win.targets(); return ts.length ? dirOf(ts[0]) : folders[win.folder].dir }

    // Another folder is being read and the rows on show aren't its: no key acts on them (win.targets), and says so
    function busy() {
        if (!win.mailReading.turning) return false
        win.say("Still reading the mail: try again in a moment")
        return true
    }

    // Delete, archive and spam move the open thread (or the picked ones) to the account's Trash, Archive or Spam
    // folder (on the server too, at the next sync, so a phone sees it the same way and the server's spam filter
    // learns from it) and open the next one. Not spam moves it back to the inbox. Threads a search found in several
    // folders move a folder at a time, and one ⌘Z takes them all back.
    // then(finish): more to do once they have moved (sortInto's rules); finish({ text, undo }) or finish(null)
    property var leaving: []            // the threads (ids) on their way: a second press doesn't move them again
    function moveThread(to, text, which, then) {
        if (!which && busy()) return
        const asked = which || win.targets(), free = asked.filter(t => leaving.indexOf(t.thread) < 0)
        if (asked.length && !free.length) return
        const ts = free.filter(t => dirOf(t) !== to)
        if (!ts.length) {
            if (then) steps.queue(next => then(more => { if (more && more.undo) steps.done(more); win.reload(true); next() }))
            return
        }
        // All that tells where from and where to, as it is now: the queue may come to it when another folder or account shows
        const groups = []
        for (const t of ts) {
            const h = homeOf(t), g = groups.find(x => x.home === h)
            if (g) g.threads.push(t); else groups.push({ home: h, threads: [t] })
        }
        for (const g of groups) {
            // Only the messages in the thread's folder: your own replies stay in Sent.
            g.query = "(" + g.threads.map(t => "thread:" + t.thread).join(" or ") + ") and (" + win.folderQuery(g.home) + ")"
            g.back = folders[g.home].dir
            g.from = win.sources(g.home)
        }
        const there = [win.account.maildir ? win.account.maildir + "/" + to : to]
        const ids = ts.map(t => t.thread)
        leaving = leaving.concat(ids)
        // Out of the list at once, so the next key acts on the next thread. A search of all folders still finds one that
        // goes to a folder it looks in: that stays, and so does the keyboard on it
        const stays = win.searcher.wide && to !== "Trash" && to !== "Spam"
        const back = stays ? () => {} : win.mailReading.take(ts)
        steps.queue(next => {
            const undos = [], failed = []
            let count = 0
            const end = () => {
                leaving = leaving.filter(i => ids.indexOf(i) < 0)
                back()
                win.reload(true)
                next()
            }
            const finish = more => {
                if (more && more.failed) failed.push(more.failed)
                if (more && more.undo) undos.push(more.undo)
                const said = (more && more.text) || text + (count > 1 ? ": " + count + " threads" : "")
                if (undos.length) steps.push({ text: said, undo: steps.all(undos) })
                // One folder's failure is said with what did move, not hidden under it
                if (failed.length) win.say((undos.length ? said + ", but not all: " : "") + failed[0], { danger: true })
                else if (undos.length) win.say(said + "   ⌘Z undoes")
                end()
            }
            const go = i => {
                if (i < groups.length) {
                    moveGroup(to, groups[i], there, undos, why => {
                        if (why) failed.push(why); else count += groups[i].threads.length
                        go(i + 1)
                    })
                }
                else if (then && undos.length) then(finish)     // some of it moved: its senders are sorted all the same
                else finish(null)
            }
            go(0)
        })
    }
    // In the inbox's folder a message shows in Inbox by its inbox tag, and anywhere else it loses the tag: but not while
    // it has a copy in an inbox (one you sent yourself, or from one of your accounts to another), which would go from
    // there too, though its file stays.
    function tagMoved(dir, ids, done) {
        if (dir === "INBOX") nm.tagIds(["+inbox"], ids, done)
        else nm.tagIds(["-inbox"], ids, done, "and not folder:/INBOX$/")
    }
    readonly property string untagged: "the mail index didn't take the change"
    // done(why): "" once it has moved, else why it didn't
    function moveGroup(to, g, there, undos, done) {
        moveIds(to, g.query, g.from, (why, ids) => {
            if (ids) undos.push(takeBack(g.back, ids, there))
            done(why)
        })
    }
    // which: a query, or a list of ids. done(why, ids): ids are the messages that did move (#4713), null when none did:
    // only they get the tag, and come back with ⌘Z. One whose file couldn't be moved stays where it shows, and is told
    // with those that did (#5840). late: ids to tag too, moved by an earlier try whose tagging failed; done's third is
    // those this one leaves so
    function moveIds(to, which, from, done, late) {
        nm.move(to, which, from, r => {
            const moved = new Set(r.ids || []), ids = [...moved].concat((late || []).filter(i => !moved.has(i)))
            const why = r.error !== undefined ? r.error || "no answer from move.py" : ""
            if (!ids.length) { done(why || "nothing was there to move. Try again after the next sync", null, []); return }
            tagMoved(to, ids, ok => done(ok ? why : untagged, ids, ok ? [] : ids))
        })
    }
    // A move's undo, for Steps, which tries one that failed once more: the files may be back by then with only their
    // tags missing, and the second try finds none of them to move (#5840)
    function takeBack(to, which, from) {
        let late = []
        return end => moveIds(to, which, from, (why, ids, left) => { late = left; end(why) }, late)
    }
    // d: to Trash, and in Trash deleted for good (after asking)
    function trash() {
        if (busy()) return
        if (hereDir() === "Trash") eraseThreads(); else moveThread("Trash", "Moved to Trash")
    }

    // Deleting for good, in Trash (or Spam, emptied): the files go, and the next sync deletes them on the server. There
    // is no ⌘Z, so it asks first (the confirm panel: Enter deletes, Esc doesn't). Only what was there when it asked goes:
    // mail that came into the folder meanwhile is newer in the index (lastmod) and stays. ts: rows that leave the list.
    function askErase(query, dir, ts, card) {
        const from = win.sources(folders.findIndex(f => f.dir === dir))
        nm.run(["count", "--output=threads", "--exclude=false", "--lastmod", query], out => {
            const w = out.trim().split(/\s+/), n = parseInt(w[0]) || 0, upTo = parseInt(w[2])
            if (isNaN(upTo)) { win.say("The mail index didn't answer: try again", { danger: true }); return }
            if (!n) { win.say(ts.length ? "Nothing there to delete" : dir + " is empty"); return }
            win.confirm = Object.assign(card(n), { run: () => {
                const back = win.mailReading.take(ts)
                steps.queue(next => nm.erase("(" + query + ") and lastmod:0.." + upTo, from, r => {
                    if (r.error) win.say(r.error, { danger: true })
                    nm.run(["count", "--output=threads", "--exclude=false", query], t => {
                        const left = parseInt(t) || 0
                        if (!r.error) win.say(!r.erased ? "Nothing deleted" : "Deleted for good: " + n + (n === 1 ? " thread" : " threads")
                                              + (left ? ". Mail that came meanwhile is still in " + dir : ""))
                        back()
                        win.reload(true)
                        next()
                    })
                }, dir))
            } })
        })
    }
    function eraseThreads() {
        const ts = win.targets()
        if (!ts.length) return
        const q = "(" + ts.map(t => "thread:" + t.thread).join(" or ") + ") and (" + win.folderQuery(homeOf(ts[0])) + ")"
        askErase(q, "Trash", ts, n => ({
            title: n === 1 ? "Delete this thread for good?" : "Delete " + n + " threads for good?",
            detail: (n === 1 ? "It is" : "They are") + " deleted here and, at the next sync, on the server. This can't be undone.",
            action: "Delete" }))
    }
    // ⌘⇧⌫: in Spam it empties Spam, anywhere else Trash. Both ask first, with the count.
    function emptyFolder() { emptyDir(folders[win.folder].dir === "Spam" ? "Spam" : "Trash") }
    function emptyDir(dir) {
        const address = win.account.address
        askErase(win.folderQuery(folders.findIndex(f => f.dir === dir)), dir, [], n => ({
            title: "Empty " + dir + "?",
            detail: (n === 1 ? "The thread" : "All " + n + " threads") + " in " + dir + " (" + address
                    + (n === 1 ? ") is" : ") are") + " deleted here and, at the next sync, on the server. This can't be undone.",
            action: "Empty " + dir }))
    }
    // u: read threads (or a mix) become unread, and unread ones read
    function toggleRead() {
        if (busy()) return
        const ts = win.targets()
        if (!ts.length) return
        const read = ts.every(t => t.tags.indexOf("unread") >= 0)
        nm.tag([read ? "-unread" : "+unread"], ts.map(t => "thread:" + t.thread).join(" or "), () => win.reload(true))
    }

    // ⇧U (here), or ✓ on a folder: every unread message in it read (⇧U with a search on: what it found, in all folders
    // or the one picked; ✓ always the whole folder), in the next sync on the server too. ⌘Z makes the same ones unread again: they carry a tag of their own until then (undoTag), so the
    // step doesn't keep thousands of ids.
    readonly property string undoTag: "nightmail-read-"
    function markAllRead(i, here) {
        const q = "(" + (here ? win.query() : win.folderQuery(i)) + ") and tag:unread"
        steps.queue(next => nm.run(["count", "--output=threads", q], t => {
            // A count that failed prints nothing: that isn't "nothing unread"
            if (!/^\s*\d+\s*$/.test(t)) { win.say("The mail index didn't answer: try again", { danger: true }); next(); return }
            const n = parseInt(t)
            if (!n) { win.say("Nothing unread here"); next(); return }
            const mark = undoTag + Date.now()
            nm.tag(["-unread", "+" + mark], q, ok => {
                if (ok) steps.done({ text: "Marked " + n + (n === 1 ? " thread" : " threads") + " read",
                                     undo: end => nm.tag(["+unread", "-" + mark], "tag:" + mark, ok => end(ok ? "" : untagged)) })
                else win.say("Not marked read: " + untagged, { danger: true })
                win.reload(true)
                next()
            })
        }))
    }

    // Threads dragged from the list onto a folder move there, as the keys move them (⌘Z too). Inbox, Archive, Spam,
    // Trash and your own folders take them; Sent and Drafts hold what you wrote, and the folder being looked at is
    // where they are.
    property var dragged: null          // the threads being dragged (a picked one drags all the picked)
    property int dropFolder: -1         // the folder under it, if it takes it; -2: New folder (made, then sorted into)
    function takesDrop(i) { return i === -2 || (folders[i].own || ["INBOX", "Archive", "Spam", "Trash"].indexOf(folders[i].dir) >= 0) && (win.searcher.wide || i !== win.folder) }
    property point dragPos              // where the pointer is: the ghost follows it (DragGhost.qml)
    property Item dragFrom: null        // the row dragged from: the drag out is released with it
    // Out of the window, the drag goes on as the desktop's (OutDrag.qml): the threads as a line each, into a
    // terminal or another app. It starts only there, so the drag to a folder stays Mail's own, with its ghost; the
    // pointer held down still reaches the window outside its edges, and Wayland lets the drag start then.
    // Brought back in, it is still the desktop's drag, which the row's handler no longer sees: a DropArea over the
    // window (DragBack.qml) asks dragBack and dropBack instead, so a folder still takes it (#4280). outThreads are the
    // threads while that drag runs: set before it starts, as Qt may run it to the drop inside threads().
    property var outThreads: null
    function dragOver(pos) {
        dragPos = pos
        if (dragged && (pos.x < 0 || pos.y < 0 || pos.x >= win.width || pos.y >= win.height)) {
            const t = dragged
            dragged = null; dropFolder = -1
            outThreads = t
            outDrag.threads(dragFrom, t)
            return
        }
        dropFolder = sidebar.dropAt(pos, takesDrop)
    }
    function dragBack(pos) {
        dropFolder = outThreads ? sidebar.dropAt(pos, takesDrop) : -1
        return dropFolder !== -1
    }
    function dropBack() {
        const t = outThreads, i = dropFolder
        outThreads = null; dropFolder = -1
        return dropInto(i, t)
    }
    // The desktop's drag ended anywhere else (another app, or nowhere)
    function outEnded() { if (outThreads) { outThreads = null; dropFolder = -1 } }
    function startDrag(t, row) {
        const all = win.isPicked(t) ? win.targets() : []
        dragged = all.length ? all : [t]
        dragFrom = row
        outDrag.prepare(dragged.length > 1 ? dragged.length + " threads" : dragged[0].subject, dragged.length > 1)
    }
    function drop() {
        outDrag.release(dragFrom)
        dragFrom = null
        const t = dragged, i = dropFolder
        dragged = null; dropFolder = -1
        dropInto(i, t)
    }
    // Threads t dropped on folder i (-1: on none, which is no drop)
    function dropInto(i, t) {
        if (!t || i === -1) return false
        // On New folder: its name asked for, then the threads sorted into it, as m's New folder… does
        if (i === -2) win.menus.newFolder(j => sortInto(j, t))
        else moveInto(i, t)
        return true
    }
    // Threads into folder i, as a drop or p (Cut.qml) puts them there: into your own folder sorting their senders, to
    // the inbox from one of yours ending that, anywhere else a plain move; ⌘Z takes each back
    function moveInto(i, t) {
        const to = folders[i].dir
        if (folders[i].own) { sortInto(i, t); return }
        if (to === "INBOX" && t.some(x => folders[homeOf(x)].own)) { unsort(t); return }
        moveThread(to, to === "Trash" ? "Moved to Trash" : to === "Archive" ? "Archived" : to === "Spam" ? "Marked as spam"
                       : dirOf(t[0]) === "Spam" ? "Not spam: moved to Inbox" : "Moved to Inbox", t)
    }
    function archive() { moveThread("Archive", "Archived") }

    // Your own folders sort by sender (#3733): threads dropped into one (or sent there with m or the menu) move as any
    // drag moves them, then their senders' mail goes there from now on, with what of theirs is in the inbox now
    // (sorting.py learn; domain: the senders' whole domains, from the menu). Dragged back to the inbox, their senders'
    // rules end (forget). One ⌘Z takes back the move and the rules.
    function sortInto(i, ts, domain) {
        const to = folders[i].dir, acc = win.account.id
        moveThread(to, "Moved to " + to, ts, finish => sorter.learn(acc, to, ts.map(t => "thread:" + t.thread), domain, r => {
            if (r.error) { finish(null); win.say(r.error, { danger: true }); return }
            const who = domain ? "everyone at " + r.added.concat(r.removed).map(x => x.domain).filter(x => x).join(", ")
                               : r.senders.length === 1 ? r.senders[0] : r.senders.length + " senders"
            const more = r.moved.length ? " (" + r.moved.length + " from the inbox too)" : ""
            finish({ text: "Mail from " + who + " goes to " + to + " from now on" + more, failed: r.failed,
                     undo: end => sorter.undo(r, u => end(u.error || "")) })
        }))
    }
    function unsort(ts) {
        const acc = win.account.id
        moveThread("INBOX", "Moved to Inbox", ts, finish => sorter.forget(acc, ts.map(t => "thread:" + t.thread), r => {
            if (r.error || !r.removed.length) { finish(null); return }
            finish({ text: "Moved to Inbox: mail from " + r.removed.map(x => sorter.describe(x)).join(", ") + " comes to the inbox again",
                     undo: end => sorter.undo(r, u => end(u.error || "")) })
        }))
    }
    // The open thread's sender stops being sorted (the thread's Stop, the menu): the mail stays where it is
    function stopSorting(rule) {
        sorter.removeRule(rule, r => {
            if (r.error) { win.say(r.error, { danger: true }); return }
            steps.done({ text: "Mail from " + sorter.describe(rule) + " comes to the inbox again",
                         undo: end => sorter.undo({ added: [], removed: r.removed }, u => end(u.error || "")) })
        })
    }
    // The reading pane's buttons, for the mouse: what the keys do (a archive, d delete, ! spam, r reply …)
    // They follow the open thread's folder (a search of all folders finds it in any), and only that: a property of its
    // own, so the buttons aren't made anew each time the list or the thread changes.
    readonly property string readerDir: win.current >= 0 && win.threads[win.current] ? dirOf(win.threads[win.current]) : folders[win.folder].dir
    readonly property var readerActions: {
        const dir = readerDir
        return [{ id: "reply", icon: "reply", text: "Reply", tip: "Reply to all", keys: "r" },
                { id: "claude", icon: "sparkles", text: "Reply with Claude", short: "Claude", tip: "Reply with Claude", keys: "⌘⇧C" },
                { id: "forward", icon: "forward", text: "Forward", tip: "Forward with the attachments", keys: "f" }]
            .concat(dir === "Archive" ? [] : [{ id: "archive", icon: "archive", text: "Archive", tip: "Archive", keys: "a" }])
            .concat([{ id: "trash", icon: "trash-2", text: dir === "Trash" ? "Delete for good" : "Delete", short: "Delete",
                       tip: dir === "Trash" ? "Delete for good (asks first)" : "Move to Trash", keys: "d" },
                     { id: "spam", icon: dir === "Spam" ? "inbox" : "ban", text: dir === "Spam" ? "Not spam" : "Spam",
                       tip: dir === "Spam" ? "Not spam: back to the Inbox" : "Mark as spam", keys: "!" }])
    }
    readonly property var windowActions: readerActions.slice(0, 3)
    function act(id, msgs) {
        if (id === "reply") win.compose("all", msgs)
        else if (id === "claude") win.compose("claude", msgs)
        else if (id === "forward") win.compose("forward", msgs)
        else if (id === "archive") archive()
        else if (id === "trash") trash()
        else if (id === "spam") spam()
        else if (id === "unread") toggleRead()
        else if (id === "single") win.open(win.current)
    }
    // ! marks the thread as spam, or in Spam as not spam.
    function spam() {
        if (busy()) return
        if (hereDir() === "Spam") moveThread("INBOX", "Not spam: moved to Inbox")
        else moveThread("Spam", "Marked as spam")
    }

    // A draft left beside its twin (DraftBar.qml, #3625) to Trash, as a thrown-away draft goes: the thread leaves it
    // out (order.js), the next sync takes it off the server, and ⌘Z brings it back to Drafts. after(): the window's
    // own update (a message window's thread is its own copy).
    function trashDraft(draftId, after) {
        const q = nm.idQuery(draftId)
        steps.queue(next => nm.move("Trash", q, [], r => {
            if (!(r.ids || []).length) win.say(r.error || "The draft isn't there any more", { danger: true })
            else {
                steps.done({ text: "Draft moved to Trash", undo: takeBack("Drafts", q, ["Trash"]) })
                if (r.error) win.say("Draft moved to Trash, but not all of it: " + r.error, { danger: true })
                if (after) after()
            }
            win.reload(true)
            next()
        }))
    }

    function undo() { steps.undo() }
}

import QtQuick
import "fresh.js" as Fresh
import "place.js" as Place

// Reading the thread list and the open thread for the window (#4714): which answer of notmuch's counts, where the list
// stands once it has come (place.js), and whose messages are on show. notmuch may take a second or more while a sync is
// indexed, and the user goes on meanwhile: an answer is put to what the window is then, never to what it was when
// asked. The state itself (threads, current, messages, picked) is shell.qml's, which the parts read.
QtObject {
    id: reading
    required property var win
    required property var finder        // Search.qml
    required property var seen          // SeenOnShow.qml
    required property var keeper        // MailKeep.qml
    readonly property var nm: win.mailer

    property int asked: 0               // the newest read of the list: an earlier one's answer is dropped
    property var want: null             // what it is for (place.js, merge), until it comes
    // Another folder, search or message is coming: the rows on show aren't its, so no key acts on them (win.targets)
    readonly property bool turning: want !== null && want.kind === Place.TURN
    // The thread win.messages are from. It may not be the one the keyboard is on: with only the list on show nothing
    // is read (listOnly), and a thread just opened hasn't come yet
    property string shown: ""

    // The timer's round. Nearly every one finds nothing new, so one run asks for notmuch's state first, and the list, the
    // counts and the message windows are read again only when something they show may have changed: the mail (its
    // revision, and how many messages there are, as one deleted doesn't raise the revision), the day (the rows' dates),
    // or what is asked (a folder made). A search by date moves with the clock, so it is always read.
    property string stamp: ""           // all that at the last round; "" when a read since failed, so the next one reads
    function missed() { stamp = "" }
    function round() {
        nm.run(["count", "--lastmod", "--exclude=false", "*"], t => {
            const state = t.trim(), byDate = /\b(date|query):/i.test(finder.text)
            const now = state === "" || byDate ? "" : [state, new Date().toDateString(), finder.query()].concat(unreadQueries()).join("\n")
            // The notes aren't in notmuch: another computer's come with the Hub's sync
            if (now !== "" && now === stamp) { win.notes.load(); return }
            stamp = now
            reload(true)
        })
    }

    // keep: the same list, staying where it is (a sync, a move, read). Else another folder's or search's, from its top.
    function reload(keep) {
        // The first read after a reload on save opens the thread that was open (MailKeep)
        ask(keep ? { kind: Place.KEEP } : { kind: Place.TURN, thread: keeper.takeThread() })
    }
    // The search's text or scope changed: another list, but the folders' counts are the same
    function searchAgain() { ask({ kind: Place.TURN, thread: keeper.takeThread() }, true) }
    // A thread opened for the user, who asked for it by name (a notification): missing() when the list hasn't it
    function find(thread, then, missing) {
        ask({ kind: Place.TURN, thread: thread, then: then, missing: missing, asked: true })
    }

    function ask(next, uncounted) {
        want = Place.merge(want, next)
        const mine = ++asked, q = finder.query()
        finder.threads(list => {
            if (mine !== asked) return
            const w = want
            want = null
            if (!list) missed()
            arrived(list ? Place.without(list, hidden, q) : null, w)
        })
        if (!uncounted) counts()
    }
    function arrived(list, w) {
        if (w.kind === Place.TURN) {
            const i = (list || []).findIndex(t => t.thread === w.thread)
            if (i < 0 && list && w.missing) { w.missing(); return }
            win.setThreads(list || [], false)
            open(i >= 0 ? i : win.threads.length ? 0 : -1, i >= 0 ? w.then : null, { quiet: !w.asked })
            win.reloaded()
            return
        }
        // notmuch couldn't answer (Notmuch.json has tried again): the list stays as it was, not empty
        if (!list) return
        const t = win.threads[win.current]
        if (w.kind === Place.REJOIN && t && t.thread === w.was) {
            const j = list.findIndex(x => x.subject === w.subject && x.timestamp === w.timestamp)
            if (j >= 0) { win.setThreads(list, true); open(j, w.then, { quiet: w.quiet, again: true }); win.reloaded(); return }
            if (w.then) win.say("That message is gone")     // not a reply to whichever thread is there now
        }
        // The open thread left the list by itself (archived on a phone) while a note is written on it: it stays until
        // the note is done (shell.qml reads the list again then), as the next one would open under the typing (#5670)
        if (t && win.readerView.noteKeys !== "" && shown === t.thread && !list.some(x => x.thread === t.thread))
            list.splice(Math.min(win.current, list.length), 0, t)
        arrange(list, true)
        win.reloaded()
    }
    // The same list, read again or without some of its threads. quiet: nobody asked for what opens now (open)
    function arrange(list, quiet) {
        const was = win.threads[win.current], had = win.picked.length
        const s = Place.settle(win.threads, win.current, win.picked, list)
        win.setThreads(list, true)
        // Threads picked stay picked, and nothing opens (it would mark one read)
        if (s.picked.length) { win.picked = s.picked; win.current = s.index; return }
        if (had || !s.found) { open(s.index, null, { quiet: quiet }); return }
        win.current = s.index
        if (Fresh.changed(was, list[s.index])) refresh(s.index)
    }

    // Threads on their way out leave the list at once, so the next key acts on the next one (two quick d's). The
    // function returned lets them show again, once they have moved or couldn't.
    property var hidden: []             // [{ thread, query }]
    function take(ts) {
        const q = finder.query(), gone = ts.map(t => ({ thread: t.thread, query: q }))
        hidden = hidden.concat(gone)
        const left = Place.without(win.threads, gone, q)
        if (left.length !== win.threads.length) arrange(left, false)
        return () => { hidden = hidden.filter(h => gone.indexOf(h) < 0) }
    }

    // The folders' numbers. They have an order of their own (counting): a search typed meanwhile reads another list but
    // no counts, and mustn't drop the ones on their way.
    property int counting: 0
    // Every folder's unread, then every account's inbox's
    function unreadQueries() {
        return win.folders.map((f, i) => win.folderQuery(i)).concat(win.accounts.map(a => win.folderQuery(0, a)))
                          .map(q => "(" + q + ") and tag:unread")
    }
    function counts() {
        const mine = ++counting, n = win.folders.length, accounts = win.accounts
        const all = win.folders.map((f, i) => i).filter(i => win.folders[i].all)
        const put = (output, queries, set) => nm.counts(output, queries, found => {
            if (mine !== counting) return
            if (found) set(found); else missed()
        })
        const byKey = (keys, found) => keys.reduce((o, k, i) => { o[k] = found[i]; return o }, {})
        put("threads", unreadQueries(), found => {
            win.unreadCounts = found.slice(0, n)
            win.inboxUnread = byKey(accounts.map(a => a.id), found.slice(n))
        })
        // Messages, not threads: a draft is one message, and two replies drafted in one thread are two
        put("messages", all.map(i => win.folderQuery(i)), found => win.allCounts = byKey(all, found))
    }

    // how.quiet: the list opened it, not the user (mail came into an empty inbox, the open thread was archived on a
    // phone): it is marked read once the window is looked at (SeenOnShow), not before. how.again: the second try,
    // after the list was read anew.
    function open(i, then, how) {
        const quiet = !!how && !!how.quiet, again = !!how && !!how.again
        // Something to do on the thread (a notification's Reply) needs it on show
        if (then && win.onePane) win.readerOpen = true
        win.current = i
        win.picked = []; win.anchorId = ""; win.marking = false
        seen.forget()
        if (win.listOnly) return
        win.htmlMode = win.settings.view
        if (i < 0) { show("", []); return }
        const t = win.threads[i]
        // By id: marking it read reloads the list (new objects) before a long thread has come back
        nm.show(t.thread, m => {
            if (!isCurrent(t.thread)) return
            // Nothing in it: indexing a sync has joined the thread to another one under a new id since the list was
            // read. The list is read again, and the thread with the same subject and date opens.
            if (m.length === 0 && !again) {
                ask({ kind: Place.REJOIN, was: t.thread, subject: t.subject, timestamp: t.timestamp, then: then, quiet: quiet })
                return
            }
            show(t.thread, m)
            if (quiet) seen.arrived([], m)
            if (then) then()
        })
        if (!quiet && t.tags.indexOf("unread") >= 0)
            nm.tag(["-unread"], "thread:" + t.thread, () => reload(true))
    }
    function show(thread, m) { shown = thread; win.messages = m }
    function isCurrent(thread) { const t = win.threads[win.current]; return !!t && t.thread === thread }

    // The open thread's messages read again where it stays open (a reply sent, a message a sync brought: fresh.js),
    // without open()'s marking read and view reset.
    function refresh(i) {
        const id = win.threads[i].thread
        // Out of sight it is read when it is next needed (messagesOf)
        if (win.listOnly) { if (shown === id) shown = ""; return }
        nm.show(id, m => {
            if (!m.length || !isCurrent(id) || !win.readerView.holds(m)) return
            const was = shown === id ? win.messages : []
            show(id, m)
            seen.arrived(was, m)
        })
    }

    // A thread's messages, for what a key does with them (r, f, ⇧H, Enter on a draft): those on show when they are
    // its, else read first. Without this a reply went to the thread opened before, not the one the list stood on.
    function messagesOf(t, then) {
        if (t.thread === shown) then(win.messages)
        else nm.show(t.thread, then)
    }

    // Opens a thread by its id: a link in Claude's answer (MailClaude.qml), in the list on show or wherever it is
    function openThread(id) {
        if (!/^[0-9a-f]+$/.test(id)) return
        const i = win.threads.findIndex(t => t.thread === id)
        if (i >= 0 && !turning) { if (win.onePane) win.readerOpen = true; open(i); return }
        nm.run(["search", "--output=messages", "--exclude=false", "thread:" + id], out => {
            const first = out.split("\n")[0].replace(/^id:/, "")
            if (first) openMessage(first, () => {}); else win.say("That thread is gone")
        })
    }

    // Opens the thread of a message in the inbox (or wherever it is now, if it has left it), then calls then().
    property int finding: 0
    function openMessage(id, then) {
        keeper.drop()
        const q = nm.idQuery(id), mine = ++finding
        nm.run(["search", "--output=files", "--exclude=false", q], files => {
            // …/<account>/<folder>/cur/<file>: the account shown becomes the message's (the one whose inbox has it,
            // when it was mailed between two of your accounts)
            const paths = files.split("\n").filter(f => f !== "")
            const m = (paths.find(f => /\/INBOX\/(cur|new)\//.test(f)) || paths[0] || "").match(/([^\/]+)\/([^\/]+)\/(cur|new)\/[^\/]+$/)
            if (!m) { win.say("That message is gone"); return }
            nm.run(["search", "--output=threads", "--exclude=false", q], t => {
                if (mine !== finding) return
                const thread = t.trim().replace(/^thread:/, "")
                // The account, the folder and the read of its list in one go: no key comes between them
                const a = win.accounts.findIndex(x => x.maildir === m[1])
                if (a >= 0 && a !== win.acct) { win.acct = a; win.setting("account", win.accounts[a].id) }
                win.folder = 0
                win.search.text = ""
                find(thread, then, () => {
                    // Not in the inbox any more: its thread, searched for in the folder the message is in now
                    // (the inbox's folder without the inbox tag is Archive).
                    const f = win.folders.findIndex((x, n) => n > 0 && x.dir === (m[2] === "INBOX" ? "Archive" : m[2]))
                    win.folder = f >= 0 ? f : win.folders.findIndex(x => x.name === "Archive")
                    // in that folder alone, as Spam and Trash aren't in a search of all folders
                    win.search.text = "thread:" + thread
                    finder.all = false
                    find(thread, then)
                })
                win.list.forceActiveFocus()
            })
        })
    }
}

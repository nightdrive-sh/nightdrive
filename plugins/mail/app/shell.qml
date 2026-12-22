import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "sender.js" as Sender
import "links.js" as Links
import "mailto.js" as Mailto
import "kit/SharedKeys.js" as Shared

// Nightdrive Mail: folders, thread list and the open thread, over notmuch.
// This file holds the window's state (account, folder, threads, the open and picked ones); Reading.qml reads them,
// and this lays the parts out. The parts are files of their own: FolderSidebar, ThreadList (ThreadRow, ListKeys),
// PickedPane, the panels (SettingsPanel, ConfirmPanel, SetupPanel), ComposeWindow and MessageWindow; acting on threads
// is Actions.qml, writing Writing.qml, IPC MailIpc.qml.
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true; more: [composeWin.dictation] }
        title: "Mail"
        implicitWidth: 1440
        implicitHeight: 900
        color: c.bg
        // Closing the window (⌘W) quits Mail: a process left without its window would only look open to `nightmail`.
        // A message still going is let finish first, and one that failed waits in Drafts.
        onClosed: { outbox.leave(); writer.used = true; writer.composeEnded() }
        // Started for a new message alone (`nightmail new` or a mailto: link with Mail closed), only the writing window
        // shows, and Mail quits when it closes (composeEnded); `nightmail open` shows this one over IPC (reveal).
        visible: Quickshell.env("NIGHTMAIL_COMPOSE_ONLY") !== "1"

        // The look, as Deck's: the apps' kit (kit/AppLook.qml)
        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        AppOption { id: optionKeys }

        Notmuch { id: nm }
        // The sidebar's spinner while mail is fetched (FetchWatch.qml); what came in shows at once, not at the timer
        FetchWatch { id: fetchWatch; onEnded: win.needsAccount ? win.loadAccounts() : win.reload(true) }
        Outbox {
            id: outbox
            nm: nm
            notifyFailures: !win.visible
            // The answered or forwarded message gets the flag phones and webmail show too (after the next sync).
            onSent: job => {
                if (job.replyId) nm.tag(["+replied"], nm.idQuery(job.replyId))
                if (job.forwardId) nm.tag(["+passed"], nm.idQuery(job.forwardId))
                win.reload(true)
            }
            onWarned: text => win.say(text, { danger: true })
            onSaved: win.reload(true)
            take: (job, byItself) => writer.take(job, byItself)
            onIdle: writer.composeEnded()
        }
        // Nightdrive Contacts' people, when it is installed: addresses to complete, a sender's card (ContactBook.qml)
        readonly property ContactBook book: ContactBook {}
        // The calendar an invitation goes in (Invitation.qml): the one picked last, for the next one
        property string inviteCalendar: ""
        // Your own notes on messages, in the thread and the search (#5670)
        readonly property NoteBook notes: NoteBook { win: win; onChanged: if (finder.on) win.reload(true) }
        onReloaded: notes.load()        // what `nightmail note` or another computer wrote meanwhile
        readonly property Invites invites: Invites { win: win }     // the cards' state and answers, by message
        // For components in their own files, which don't see this file's ids.
        readonly property QtObject look: c
        readonly property QtObject option: optionKeys      // ⌥ + a character with a Mac layout (Search.optionKey)
        readonly property QtObject mailer: nm
        // The thread list and its search (ThreadList.qml), which most of what is below moves and reads
        readonly property ListView list: threadList.list
        readonly property Item search: threadList.search
        readonly property Item readerView: reader     // the open thread (MailKeep keeps its scroll)

        // Settings (⌘,), kept in $XDG_CONFIG_HOME/nightmail/settings.json (~/.config), as the rest of Mail.
        property var settings: ({ composeFloats: true, view: 0 })
        FileView {
            id: settingsFile
            path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/nightmail/settings.json"
            watchChanges: true
            onFileChanged: reload()
            onLoaded: { try { win.settings = Object.assign({ composeFloats: true, view: 0 }, JSON.parse(text())) } catch (e) {} }
        }
        function setting(key, value) {
            const s = Object.assign({}, settings); s[key] = value; settings = s
            settingsFile.setText(JSON.stringify(s, null, 2) + "\n")
            if (key === "view") htmlMode = value     // the open thread shows the change at once
        }

        MailIpc { win: win; writer: writer; fetchWatch: fetchWatch }

        // @NAME in a query is the account's folder NAME, @{NAME} one whose name has more than letters (folderQuery)
        readonly property var mailFolders: [
            { name: "Inbox", dir: "INBOX", glyph: "inbox", query: "@INBOX and tag:inbox" },
            { name: "Sent", dir: "Sent", glyph: "send", query: "@Sent" },
            // Drafts are read: the sidebar counts them all, as Apple Mail does, where the others count the unread (all)
            { name: "Drafts", dir: "Drafts", glyph: "file-pen", query: "@Drafts", all: true },
            // Archived before archive moved mail to the Archive folder: in the inbox's folder without the inbox tag. Gmail's
            // Archive (All Mail) holds the inbox's messages too, and Trash and Spam lose theirs only at the next sync.
            { name: "Archive", dir: "Archive", glyph: "archive", query: "(@Archive and not @INBOX and not @Trash and not @Spam) or (@INBOX and not tag:inbox)" },
            { name: "Spam", dir: "Spam", glyph: "ban", query: "@Spam" },
            { name: "Trash", dir: "Trash", glyph: "trash-2", query: "@Trash" }
        ]
        // Then the account's own folders, which sort by sender (Sorting.qml, #3733). Gmail's Archive (All Mail) holds
        // their mail too, so Archive leaves it out.
        readonly property var ownFolders: (sorter.byAccount[account.id] || []).map(n => ({ name: n, dir: n, glyph: "folder", query: "@{" + n + "}", own: true }))
        readonly property var folders: mailFolders.map(f => f.dir !== "Archive" ? f : Object.assign({}, f, {
            query: f.query.replace("and not @Spam)", "and not @Spam" + ownFolders.map(o => " and not " + o.query).join("") + ")") }))
            .concat(ownFolders)
        // A folder made or deleted moves the ones after it: the folder on show stays by its name (Inbox if it went)
        property string folderDir: "INBOX"
        onFolderChanged: folderDir = folders[folder] ? folders[folder].dir : "INBOX"
        onFoldersChanged: {
            const i = folders.findIndex(f => f.dir === folderDir)
            if (i !== folder) folder = Math.max(0, i)
        }
        Sorting {
            id: sorting
            mailer: nm
            // The folder on show keeps showing under its new name (onFoldersChanged finds it by folderDir)
            onRenamed: (acc, was, now) => { if (acc === win.account.id && win.folderDir === was) win.folderDir = now }
        }
        readonly property QtObject sorter: sorting
        readonly property int arrowStep: 80     // px an arrow key scrolls the message
        readonly property int headerHeight: 22  // the folders' title line and the list's search line
        readonly property int headerGap: 30     // from them to the first folder and the first message
        // The apps' lines (#3977, as Notes'): the logo's top (Tasks' place), the search's and the reading bar's top
        // level with it, and the first rows' top, the folders' and the messages'
        FontMetrics { id: name17; font.family: c.mono; font.pixelSize: 17; font.weight: Font.Bold }
        readonly property int logoTop: c.top - (c.compact ? 0 : 2) - 2
        readonly property int barTop: c.top - (c.compact ? 0 : 2) - 7
        readonly property real rowsTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
        readonly property int undoDepth: 20     // steps ⌘Z can take back
        property int folder: 0
        // Narrow windows: the folders hide below foldersMin (⌘B shows them all the same), and below twoPanes the list
        // and the open thread take turns: a click or Enter opens the thread, Esc or ← goes back to the list
        readonly property int foldersMin: 960
        readonly property int twoPanes: 720
        property var foldersChoice: null    // ⌘B's, over what the width says
        readonly property bool showFolders: covered || crowded ? false : foldersChoice !== null ? foldersChoice : width >= (claudeShown ? claudeFoldersMin : foldersMin)
        readonly property bool onePane: width < twoPanes
        // Claude beside the thread (MailClaude.qml, #5133), as Notes' beside its note: with it the folders make way up to
        // claudeFoldersMin and the list up to claudeRoom, and in one pane so does all the rest
        property bool claudeShown: false
        readonly property int claudeFoldersMin: 1380
        readonly property int claudeRoom: 1000
        readonly property bool crowded: claudeShown && !onePane && width < claudeRoom
        readonly property bool covered: claudeShown && onePane
        readonly property bool claudeHere: claude.can && !claudeShown
        function claudeKeys() { claude.takeKeys() }
        function showClaude(on) {
            claudeShown = on
            if (on) Qt.callLater(claude.takeKeys); else list.forceActiveFocus()
        }
        // What made way for Claude is asked for: it comes back in its place
        function roomForLists() { if (covered || crowded) showClaude(false) }
        function askClaude(text) { showClaude(true); claude.send(text) }
        function openThread(id) { if (covered) showClaude(false); reading.openThread(id) }
        property bool readerOpen: false     // in one pane: the thread shows instead of the list
        // Only the list on show: moving in it points at a thread without opening it, so passing one by doesn't mark it
        // read; Enter, → or a click opens it
        readonly property bool listOnly: onePane && !readerOpen
        function openReader() { if (onePane && current >= 0) { readerOpen = true; reader.contentY = 0; open(current) } }
        // Wide again: the list may have moved on from the thread on show
        onOnePaneChanged: {
            readerOpen = false
            if (!onePane && current >= 0 && !picked.length && !reading.isCurrent(reading.shown)) reading.open(current, null, { quiet: true })
        }
        property int htmlMode: 0            // h cycles: 0 text, 1 HTML on the dark page, 2 HTML on light paper; each thread opens in settings.view
        // The accounts (compose.py accounts: { id, name, address, maildir, signature }), each with its own folders: Mail
        // shows one at a time, its mail being what lies under its folder in ~/Mail. Tab changes it.
        property var accounts: []
        property int acct: 0
        readonly property var account: accounts[acct] || { id: "", address: "", maildir: "", signature: "" }
        property var inboxUnread: ({})      // unread threads in each account's inbox, by id
        function pickAccount(i, stay) {
            if (i === acct || i < 0 || i >= accounts.length) return
            acct = i
            setting("account", accounts[i].id)
            pickFolder(0, stay)
        }
        // A folder's query in the account shown (or another one). The account and the folder are one path term: notmuch
        // matches each term against any of a message's files, so "path:account/** and folder:INBOX" would also take a
        // message mailed between two of your accounts, from the other one's inbox.
        function folderQuery(i, a) {
            return "(" + folders[i].query.replace(/@\{([^}]*)\}|@(\w+)/g, (m, braced, d) => folderTerm(braced || d, a)) + ")"
        }
        function folderTerm(dir, a) {
            const m = (a || account).maildir
            return m ? "path:\"" + m + "/" + dir + "/**\"" : "folder:/" + dir + "$/"
        }
        // Where the files of the folder being looked at are, for move.py and erase.py: only those move
        function sources(i) {
            const m = account.maildir, d = folders[i].dir
            return (d === "Archive" ? ["Archive", "INBOX"] : [d]).map(x => m ? m + "/" + x : x)
        }
        property var threads: []
        property int current: -1
        property var messages: []
        property var unreadCounts: ({})
        property var allCounts: ({})        // the messages in the folders marked all (Drafts), by index

        // The search: all the account's folders but Spam and Trash, or only the one picked (Search.qml, #3655)
        Search { id: finder; win: win }
        readonly property QtObject searcher: finder     // for the parts in their own files
        function query() { return finder.query() }
        function homeOf(t) { return finder.homeOf(t) }

        // A new array is a new model: the ListView starts again at the top with its currentIndex at 0, and current, often
        // unchanged (the thread after an archived one has its index), doesn't set it back. stay: the same folder read
        // anew (a sync, a move, read), so the list keeps its place; a folder or a search of its own starts at the top.
        function setThreads(l, stay) {
            const y = list.contentY
            threads = l
            if (!stay) return
            list.currentIndex = Qt.binding(() => current)
            list.contentY = Math.max(list.originY - list.topMargin,
                                     Math.min(y, list.originY + list.contentHeight + list.bottomMargin - list.height))
        }

        // Reading the list and the open thread (Reading.qml, #4714). After each list: the message windows look whether
        // their thread has grown (MessageWindow.qml)
        signal reloaded()
        Reading { id: reading; win: win; finder: finder; seen: seen; keeper: mailKeep }
        readonly property QtObject mailReading: reading
        function reload(keep) { reading.reload(keep) }
        function open(i, then) { reading.open(i, then) }
        function openMessage(id, then) { if (covered) showClaude(false); reading.openMessage(id, then) }
        // What a refresh brought is marked read once the thread can be seen in the active window (SeenOnShow.qml)
        SeenOnShow { id: seen; nm: nm; shown: reader.visible && reader.Window.active; onMarked: win.reload(true) }

        // Writing (Writing.qml) and its window (ComposeWindow.qml). compose and mailtoFields stay callable here: the
        // keys, IPC and Thread.qml's links (app.compose) ask for them on the window.
        Writing { id: writer; quitting: () => claudeDraft.quit(); win: win; composeWin: composeWin; outbox: outbox }
        function compose(mode, msgs, fields) { writer.compose(mode, msgs, fields) }
        function mailtoFields(url) { return Mailto.fields(url) }

        // A thread in a window of its own (a double click or Enter in the list): it floats or tiles like the writing
        // window, and keeps its own keys.
        function openWindow(i) {
            const t = threads[i]
            if (!t) return
            nm.show(t.thread, m => { if (m.length) messageWindow.createObject(shell, { msgs: m, threadId: t.thread, win: win, ops: ops }) })
        }

        // An attachment opens in the app the desktop picks for it (a double click on its chip), or is saved.
        function openPart(msg, f) {
            say("Opening " + f.name + "…")
            nm.part("open", msg.id, f.part, f.name, r => {
                if (r.error) { say(r.error); return }
                Qt.openUrlExternally(fileUrl(r.path))
                say("")
            })
        }
        // The newest message with HTML, as a page in the browser (lib/parts.py html)
        function openBrowser(msgs) {
            if (!msgs) { writer.withThread(m => openBrowser(m)); return }
            const m = msgs.slice().reverse().find(x => x.html !== "")
            if (!m) { say("This thread has no HTML version"); return }
            nm.page(m.id, r => {
                if (r.error) { say(r.error); return }
                Qt.openUrlExternally(fileUrl(r.path))
            })
        }
        // Saving goes straight to the downloads folder, without asking (#3627), or to dir (the chip menu's Save to…,
        // #4307); the toast says where, with Open and Show in folder, and no folder opens by itself
        // A path as a URL: a name with #, ? or %xx ("Invoice #12.pdf") is a fragment, a query or an escape otherwise,
        // and the file isn't found
        function fileUrl(p) { return "file://" + p.split("/").map(encodeURIComponent).join("/") }
        function savePart(msg, f, dir) { nm.part("save", msg.id, f.part, f.name, r => saved(r.error, r.path ? [r.path] : []), dir) }
        function saveAll(msg, dir) { nm.saveAll(msg.id, msg.files, r => saved(r.error, r.paths || []), dir) }
        function saved(error, paths) {
            if (error || !paths.length) { say(error || "Nothing was saved", { danger: true }); return }
            const home = Quickshell.env("HOME")
            const dir = paths[0].replace(/\/[^\/]*$/, "").replace(home, "~")
            const show = { label: "Show in folder", run: () => nm.showSaved(paths) }
            if (paths.length === 1)
                say("Saved " + paths[0].replace(/^.*\//, "") + " to " + dir,
                    { actions: [{ label: "Open", run: () => Qt.openUrlExternally(fileUrl(paths[0])) }, show] })
            else say("Saved " + paths.length + " attachments to " + dir, { actions: [show] })
        }
        function size(n) {
            if (n < 0) return ""
            if (n < 1024) return n + " B"
            if (n < 1024 * 1024) return Math.round(n / 1024) + " kB"
            return (n / 1024 / 1024).toFixed(1) + " MB"
        }

        function scrollMessage(dy) {
            reader.cancelFlick()
            reader.contentY = Math.max(0, Math.min(reader.contentHeight - reader.height, reader.contentY + dy))
        }

        // Several threads picked (⇧-click, Ctrl-click, ⇧↑ ⇧↓, ⌘A): archive, delete, spam, u and a drag act on them all,
        // and the reading pane says how many. Without any, they act on the open thread (while another folder is being read, on none). current is then where the
        // keyboard is, and the open thread's messages stay as they were (opening one would mark it read).
        property var picked: []             // the picked threads' ids; empty: only the open thread
        property string anchorId: ""        // the thread a ⇧ range starts from
        function isPicked(t) { return picked.indexOf(t.thread) >= 0 }
        function targets() { return reading.turning ? [] : picked.length ? threads.filter(isPicked) : threads[current] ? [threads[current]] : [] }
        function pickRange(i) {
            if (i < 0 || i >= threads.length) return
            let a = threads.findIndex(t => t.thread === anchorId)
            if (a < 0) a = current
            if (a === i) { open(i); return }
            picked = threads.slice(Math.min(a, i), Math.max(a, i) + 1).map(t => t.thread)
            anchorId = threads[a].thread
            current = i; marking = false
        }
        // s marks the thread the keyboard is on (or unmarks it) and goes on to the next, as in Files. While marking,
        // j k move the keyboard and keep the marks (ListKeys.qml); any other way of opening a thread drops them. With
        // the last mark gone the next thread opens, so the keys never act on one that isn't shown.
        property bool marking: false
        function markNext() {
            const t = threads[current]
            if (!t) return
            const next = Math.min(current + 1, threads.length - 1)
            picked = isPicked(t) ? picked.filter(p => p !== t.thread) : picked.concat([t.thread])
            if (!picked.length) { open(next); return }
            anchorId = t.thread; marking = true; current = next
        }
        function moveMarking(i) { if (i >= 0 && i < threads.length) current = i }
        function togglePick(i) {
            const id = threads[i].thread
            const base = picked.length ? picked : threads[current] ? [threads[current].thread] : []
            const next = base.indexOf(id) >= 0 ? base.filter(p => p !== id) : base.concat([id])
            if (next.length <= 1) { open(next.length ? threads.findIndex(t => t.thread === next[0]) : i); return }
            picked = next; anchorId = id; current = i
        }
        function pickAll() {
            if (threads.length < 2) return
            picked = threads.map(t => t.thread); anchorId = threads[0].thread
        }

        // Moving, deleting, read and unread, ⌘Z and dragging to a folder (Actions.qml)
        Actions { id: ops; win: win; sidebar: sidebar; outDrag: outDrag; onIdle: writer.composeEnded() }
        // Your own folders' menu (m) and a new folder's name (SortMenus.qml)
        SortMenus { id: sortMenus; win: win; ops: ops; menu: sortMenu; prompt: folderPrompt }
        readonly property QtObject menus: sortMenus
        readonly property Item threadMenu: rowMenu
        // x and p: cut threads, moved into another folder (Cut.qml, #4126)
        readonly property QtObject cuts: Cut { win: win; ops: ops }
        readonly property QtObject operations: ops      // for the parts that don't get ops (RulesSettings.qml)
        // In one of your own folders: the rule that brought the open thread there, for its Stop (RuleLine.qml)
        readonly property var openRule: {
            const t = threads[current], f = t ? folders[homeOf(t)] : null
            if (!f || !f.own || !messages.length || reading.shown !== t.thread) return null
            const a = sortMenus.senderOf(messages), r = a ? sorter.ruleFor(account.id, a) : null
            return r && r.folder === f.dir ? r : null
        }
        // Deleting for good asks first (ConfirmPanel.qml): { title, detail, action, run }
        property var confirm: null
        onConfirmChanged: if (confirm) confirmPanel.forceActiveFocus(); else list.forceActiveFocus()

        // What just happened, in the kit's toast at the top of the window (a line under the list went unnoticed);
        // say("") takes it away; opts are AppToast.show's (danger: a failure, which stays longer)
        signal said(string text, var opts)      // for a message window in front (MessageWindow.qml)
        function say(t, opts) { toast.show(t, opts); said(t, opts) }

        // stay: picked from the keyboard in the folders (Panes.qml), which keep it; a click goes back to the list
        function pickFolder(i, stay) { folder = i; search.text = ""; reload(false); if (!stay) panes.pane = "list"; list.forceActiveFocus() }
        Panes { id: panes; win: win }

        // The region's way (Settings › Region): 9:30 today, Yesterday, Tue, 28.10.; in full in the read view
        function when(ts) { return Regional.relative(new Date(ts * 1000)) }
        function fullDate(ts) {
            const d = new Date(ts * 1000)
            return Regional.format(d, "long") + ", " + Regional.format(d, "time")
        }
        // A sender's name and address (sender.js: a name may hold text that looks like a tag)
        function name(from) { return Sender.name(from) }
        function address(from) { return Sender.address(from) }
        // Plain text to rich text: links clickable, quoted lines quiet (links.js)
        function rich(t) { return Links.rich(t, c.accent, c.faint) }

        Component.onCompleted: {
            // Marks of mark-all-read steps that can't be undone any more (the last run's)
            nm.run(["search", "--output=tags", "tag:/^" + ops.undoTag + "/"], t => {
                const old = t.split("\n").filter(x => x.indexOf(ops.undoTag) === 0)
                if (old.length) nm.tag(old.map(x => "-" + x), old.map(x => "tag:" + x).join(" or "))
            })
            loadAccounts()
            outbox.load()
            fetchWatch.check()
            book.load()
            notes.load()
            list.forceActiveFocus()
        }
        // Without an account yet (no account.conf), Mail offers to set one up (setupPanel), and looks again with each
        // round of the timer below, so the inbox shows once the setup has written it.
        property bool needsAccount: false
        function loadAccounts() {
            nm.compose(["accounts"], r => {
                if (r.error) { needsAccount = true; writer.ready(); reload(false); return }
                needsAccount = false
                accounts = r.accounts
                sorter.load()
                acct = Math.max(0, accounts.findIndex(a => a.id === (mailKeep.account || settings.account)))
                writer.ready()
                reload(false)
            })
        }
        // The accounts read again (a signature changed in Settings or by `nightmail signature`), staying on this one
        function reloadAccounts() {
            nm.compose(["accounts"], r => {
                if (r.error) return
                const id = account.id
                accounts = r.accounts
                acct = Math.max(0, accounts.findIndex(a => a.id === id))
            })
        }
        onNeedsAccountChanged: if (needsAccount) setupPanel.forceActiveFocus(); else list.forceActiveFocus()

        // Picks up what the mail sync brought in.
        Timer { interval: 30000; running: true; repeat: true; onTriggered: win.needsAccount ? win.loadAccounts() : win.reload(true) }

        // Mac Mail's keys, with ⌘⇧C (Ctrl+Shift+C) for Claude's reply. Nightdrive sends ⌘Z ⌘R ⌘F to apps as Ctrl+…, which are also the PC mail apps' keys;
        // ⌘N, ⌘B and ⌘⇧C arrive as Super (Meta) + the key. ⌘⏎ opens a terminal, so sending stays Ctrl+⏎.
        Shortcut { sequences: ["/", "Ctrl+F"]; enabled: !sourcePanel.shown; onActivated: { win.roomForLists(); win.search.forceActiveFocus() } }   // the source finds in itself
        // ⌥F: the search in all folders, or only the one picked (Search.qml)
        Shortcut { sequence: "Alt+F"; enabled: finder.on; onActivated: finder.toggle() }
        Shortcut { sequences: ["Meta+Shift+C", "Ctrl+Shift+C"]; onActivated: win.compose("claude") }
        // ⌘R fetches new mail now (`nightmail sync`, which shows it once indexed), as Mac Mail's Get New Mail
        Shortcut { sequence: "Ctrl+R"; onActivated: { win.reload(true); nm.nightmail(["sync"]) } }
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: win.compose("new") }
        // ⌘⇧N: a new folder of your own, as in Files and every app whose sidebar has folders (#4248)
        Shortcut { sequences: ["Ctrl+Shift+N", "Meta+Shift+N"]; enabled: !win.needsAccount; onActivated: win.menus.newFolder() }
        Shortcut { sequence: "Ctrl+Q"; onActivated: writer.quit(false) }
        Shortcut { sequences: ["Meta+,", "Ctrl+,"]; onActivated: win.showSettings = !win.showSettings }
        Shortcut { sequence: "Ctrl+Z"; onActivated: ops.undo() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: { const on = !win.showFolders; win.roomForLists(); win.foldersChoice = on } }
        // ⌘J: Claude (MailClaude.qml), every app's key: shows it, goes to it, and from there hides it
        Shortcut {
            sequences: ["Ctrl+J", "Meta+J"]
            enabled: content.enabled && !win.needsAccount
            onActivated: claude.turn(win.claudeShown, on => win.showClaude(on))
        }
        // ⌘⌥U: the open message's source, as Mac Mail's Raw Source (SourcePanel.qml, #5077)
        Shortcut { sequences: ["Ctrl+Alt+U", "Meta+Alt+U"]; enabled: !win.showSettings; onActivated: win.viewSource() }
        // i: a note under the open thread's message. Its messages may not be on show yet, or only the list is
        function threadShown() { return !listOnly && !reading.turning && messages.length > 0 && reading.isCurrent(reading.shown) }
        function writeNote() {
            // The thread the menu is on: a marked one isn't where the keyboard is (s went on to the next)
            const t = targets()[0], i = t ? threads.indexOf(t) : -1
            if (i < 0) return
            if (i === current && !picked.length && threadShown()) reader.pick.write()
            else reading.open(i, () => reader.pick.write())
        }
        // The thread the keys are on, as r and f take it (Writing.withThread): the messages on show may be another's
        // (a narrow window's list alone, a thread just opened whose messages haven't come)
        function viewSource() { writer.withThread(m => sourcePanel.show(m)) }

        RowLayout {
            id: content          // what a panel turns off while it shows (AppPanel.behind)
            anchors.fill: parent
            // ? and Ctrl+? show the keys (KeySheet.qml)
            Keys.onPressed: e => sheet.pressed(e)
            AppPointer { c: win.look }      // the pointer hides the keys' frame
            spacing: 0

            FolderSidebar {
                id: sidebar
                win: win; ops: ops; panes: panes; outbox: outbox
                fetching: fetchWatch.fetching
                onSettings: win.showSettings = true
            }

            ThreadList { id: threadList; win: win; ops: ops; writer: writer; panes: panes; sheet: sheet; reader: reader }

            // The open thread, or how many are picked and what can be done to them
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !win.covered && (!win.onePane || win.readerOpen)
                Thread {
                    id: reader
                    anchors.fill: parent
                    visible: win.picked.length === 0
                    back: win.onePane
                    corner: claudeButton.visible ? width - claudeButton.x + 4 : 0
                    onGoBack: { win.readerOpen = false; win.list.forceActiveFocus() }
                    app: win; c: app.look; nm: app.mailer
                    messages: win.messages
                    htmlMode: win.htmlMode
                    onCycleHtml: win.htmlMode = (win.htmlMode + 1) % 3
                    onOpenBrowser: win.openBrowser(win.messages)
                    onResumeDraft: draftId => win.compose("resume", win.messages, { id: draftId })
                    onTrashDraft: draftId => ops.trashDraft(draftId)
                    actions: ops.readerActions
                    onAct: id => ops.act(id)
                    sortRule: win.openRule
                    onStopSorting: ops.stopSorting(win.openRule)
                    onSource: m => sourcePanel.show([m])
                    onNoteFinished: { win.list.forceActiveFocus(); win.reload(true) }
                }
                PickedPane { win: win; ops: ops }
                // In the corner also over what is picked, and over an empty folder
                ClaudeButton {
                    id: claudeButton
                    visible: win.claudeHere
                    z: 3
                    x: parent.width - width - (win.onePane ? 12 : c.pad + 16); y: win.barTop
                    c: win.look
                    tip: "Ask Claude about your mail"
                    asks: claude.ask !== null
                    onClicked: win.showClaude(true)
                }
            }

            // A card with room around it, as Notes'
            MailClaude {
                id: claude
                visible: win.claudeShown && can
                Layout.fillWidth: win.onePane
                Layout.preferredWidth: win.onePane ? -1 : Math.round(Math.min(460, (win.width - (sidebar.visible ? sidebar.width : 0) - threadList.width) * 0.45))
                Layout.fillHeight: true
                Layout.margins: 14
                win: win; ops: ops; writer: writer
                c: win.look
                toast: toast
                onHide: win.showClaude(false)
                onLeave: win.list.forceActiveFocus()
                onOpenThread: id => win.openThread(id)
                // Asked while it is hidden: said once, and the button says it until it is answered
                onAskChanged: if (ask && !win.claudeShown) win.say("Claude asks you something", { actions: [{ label: "Answer", run: () => win.showClaude(true) }] })
            }
        }

        DragGhost { ops: ops; c: win.look }
        // Threads dragged out of the window, as a line Claude reads them by (OutDrag.qml, #3611)
        OutDrag { id: outDrag; c: win.look; onActiveChanged: if (!active) ops.outEnded() }
        DragBack { ops: ops }       // the same threads brought back in before the drop: a folder still takes them

        // Settings (SettingsPanel.qml), confirming a delete for good (ConfirmPanel.qml) and the first start (SetupPanel.qml)
        property bool showSettings: false
        onShowSettingsChanged: if (showSettings) settingsPanel.forceActiveFocus(); else list.forceActiveFocus()
        SettingsPanel { id: settingsPanel; behind: content; win: win }
        ConfirmPanel { id: confirmPanel; behind: content; win: win }
        SetupPanel { id: setupPanel; behind: content; win: win }
        SourcePanel { id: sourcePanel; behind: content; win: win }
        AppToast { id: toast; c: win.look }
        RowMenu { id: rowMenu; win: win; ops: ops }   // a right click on a thread (#4296)
        AppMenu { id: sortMenu; c: win.look; placeholder: "Folder"; menuWidth: 380; onPicked: item => item.run() }
        AppPrompt { id: folderPrompt; behind: content; c: win.look; onClosed: win.list.forceActiveFocus() }

        property alias cheats: sheet.shown

        readonly property var noteHelp: [["i", "Write a note under the newest message, or the one w b are on"], ["w  b", "Next, previous message or note in the thread"], ["Ctrl ⏎", "Save the note"],
                                         Shared.like("open", "⏎", "On a note: edit it"), Shared.like("delete", "d", "On a note: delete it"), Shared.line("close", "Cancel; let go of the message")]
        readonly property var keyHelp: [
            { title: "Read", keys: [Shared.line("move"), Shared.line("ends"), Shared.line("open", "Open in a window"), Shared.like(["close", "back"], "Esc  ←  h", "Back to the list (narrow window)"), ["PgUp PgDn", "In the list alone: a page in it"], Shared.like("move", "↑ ↓", "In the thread alone: scroll it"), ["Space ⇧Space  PgDn PgUp", "Page down, up"], ["t", "HTML or text"], [".", "Show or hide earlier messages quoted in a reply"], ["⇧H", "HTML in the browser"], ["⌘⌥U", "The message's source, all its headers"],
                                    Shared.line("search", "Search all folders but Spam, Trash"), ["⌥F  Tab", "Search only this folder, or all"], Shared.line("close", "Clear the search")] },
            { title: "Act", keys: [["a", "Archive"], Shared.like("delete", "d  Del  ⌫  ⌘⌫", "Move to Trash (in Trash: delete)"), ["!", "Spam (in Spam: not spam)"], ["m", "Move to your folder, or a new one: its sender's mail goes there too"], Shared.line("cut", "Cut (Esc: let go)"), Shared.line("paste", "Move what was cut into this folder"), Shared.line("undo"), ["u", "Unread (again: read)"], ["⇧U", "Mark all read"], Shared.line("copy", "Copy Message ID, for Claude (text selected: the text)"), ["Right-click  Menu  ⇧F10", "Copy Message ID and these"], Shared.line("reload", "Fetch new mail"),
                                   Shared.like("select", "s", "Select, and on to the next"), Shared.like("select", "⇧↑ ⇧↓  ⇧-click", "Select several"), ["Ctrl-click", "Select or leave out"], Shared.like("select", "⌘A", "Select all")] },
            { title: "Write", keys: [Shared.line("new", "New message"), ["r", "Reply to all"], ["⇧R", "Reply to the sender only"], ["f", "Forward"],
                                     Shared.like("open", "⏎", "Continue a draft (in Drafts)"), ["⌘⇧C", "Reply with Claude"], ["⌘⇧C", "…from the selected text"],
                                     ["⌘⇧A", "Attach files"], Shared.like("paste", "⌘V", "Paste: copied files are attached"),
                                     ["Ctrl ⏎", "Send"], ["⌘S", "Save in Drafts"], Shared.line("close", "Close (Esc Esc: throw away)")] },
            { title: "Notes", keys: noteHelp },
            { title: "Claude", keys: [Shared.line("claude", "Ask about your mail; again, hide it"), ["⇧Tab", "To its newest card: ← → its button, ↑ ↓ another card, ⏎ press"]] },
            { title: "Folders", keys: [Shared.line("stepView", "Previous, next"), Shared.line("views", "Go to a folder"), Shared.line("back", "To the folders"), Shared.line("panes", "To the folders, and back"), Shared.line("move", "In the folders: previous, next"), Shared.like("open", "l  o  →  ⏎", "Back to the list"), ["Ctrl Tab  Ctrl ⇧Tab", "Next, previous account"], Shared.line("newFolder", "New folder of your own"), ["⌘⇧⌫", "Empty Trash (in Spam: Spam)"], Shared.like("delete", "d  Del  ⌫", "In the folders: delete your own folder (asks first)"), Shared.like("rename", "F2", "In the folders: rename your own folder (or double-click it)"), Shared.line("sidebar", "Hide or show"), Shared.line("settings"), Shared.line("help"), Shared.line("quit")] }
        ]

        KeySheet { id: sheet; c: win.look; groups: win.keyHelp }
    }

    // What is written to Claude and not sent, on disk until it is (#5048), and a note not saved yet (#5670)
    AppDraft {
        id: claudeDraft
        name: "mail"
        value: claude.unsent || win.notes.unsaved ? Object.assign({}, claude.unsent, win.notes.unsaved ? { notes: win.notes.unsaved } : {}) : null
        put: (saved, reloaded) => {
            if (saved.drafts) claude.putBack(saved)
            if (saved.notes) win.notes.putBack(saved.notes, reloaded)
            return true
        }
        leave: () => writer.quit(true)
        onFailed: why => win.say(why, { danger: true })
    }

    ComposeWindow { id: composeWin; win: win; writer: writer }
    // The attachments' cache cleared of what is old (parts.py prune): a few minutes after the start, once a writing
    // window kept over a reload is back with its files, then daily for a Mail that runs for weeks
    Timer {
        interval: 5 * 60 * 1000; running: true; repeat: true
        onTriggered: { interval = 24 * 3600 * 1000; nm.pruneParts(composeWin.composer.attachments || []) }
    }
    // Where the window is, and what is being written, over a reload on save (#4178)
    MailKeep { id: mailKeep; win: win; composeWin: composeWin; writer: writer }

    // win and ops are given as it opens (openWindow): bound here, they came out undefined in the window
    Component { id: messageWindow; MessageWindow {} }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

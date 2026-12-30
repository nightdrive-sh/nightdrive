import QtQuick
import qs.kit
import "twins.js" as Twins

// Writing: a new message, a reply (or one Claude drafts), a forward or a draft taken up again, in the writing window
// (ComposeWindow.qml), then sending it (Outbox.qml) or saving it in Drafts. Apart from shell.qml, which holds the main
// window; this is the part between the open thread and the writing window.
QtObject {
    required property var win
    required property var composeWin
    required property var outbox
    required property var keeper            // MailKeep.qml: whose exit it is
    readonly property var composer: composeWin.composer
    readonly property var autosave: composeWin.autosave
    readonly property var nm: win.mailer

    // An account is needed to write from, with its signature: what is asked before they are read (`nightmail new` and a
    // mailto: link start Mail) waits for them (shell.qml's loadAccounts calls ready)
    property bool known: false
    property var queue: []
    function ready() {
        known = true
        const q = queue; queue = []
        for (const fn of q) fn()
    }
    // One per message asked for: a reply's or a draft's text comes from compose.py a moment later, and is no longer
    // wanted if something else has been opened meanwhile, or asked for after it
    property int asked: 0
    function fetch(args, then) {
        const mine = ++asked
        nm.compose(args, r => {
            if (mine !== asked || composeWin.visible) return
            if (r.error) { win.say(r.error); return }
            then(r)
        })
    }
    function oneAtATime() { composer.failed = true; composer.status = "Mail writes one message at a time: send or close this one first" }

    // Writing: mode "new", "reply" (to the sender), "all", "claude" (a reply Claude drafts) or "forward", all on the
    // thread's last message, or "resume" to write on the thread's draft. The thread is msgs (a
    // message window's), or the one the list stands on.
    function compose(mode, msgs, fields) {
        if (!known) { queue = queue.concat([() => compose(mode, msgs, fields)]); return }
        if (composeWin.visible) { oneAtATime(); return }
        if (mode === "new") {
            // From the account shown, with its signature under the text
            const f = Object.assign({}, fields || {}, { account: win.account.id })
            if (win.account.signature) f.body = (f.body || "") + "\n\n" + win.account.signature
            composer.start(newTitle, f); showCompose(); return
        }
        if (!msgs) { withThread(m => compose(mode, m, fields)); return }
        const all = msgs
        if (mode === "resume") {
            const d = draft(all, fields && fields.id)
            if (!d) return
            fetch(["resume", d.id], r => {
                composer.start("Draft", r)
                // A reply's draft keeps ⌘⇧C, when the message it answers is here.
                const answers = r.in_reply_to.replace(/[<>\s]/g, "")
                if (answers && all.some(m => m.id === answers)) composer.replyId = answers
                else if (answers) answeredIndexed(answers)
                showCompose()
                markOutside(answers)
                warnTwins(all, answers, d.id)
            })
            return
        }
        const last = all.filter(m => !m.draft).pop()
        if (!last) return
        if (mode === "forward") {
            fetch(["forward", last.id], r => {
                composer.start("Forward", r)
                composer.forwardId = last.id
                showCompose()
            })
            return
        }
        fetch(["reply", last.id].concat(mode === "reply" ? [] : ["all"]), r => {
            composer.start(mode === "reply" ? "Reply to sender" : "Reply", r)
            composer.replyId = last.id
            showCompose()
            warnTwins(all, last.id, "")
            if (mode === "claude") composer.rewrite()
        })
    }
    // A reply Claude proposed in its pane (OfferReply.qml, #5133), to check and send: the fields are the mail's own
    // (lib/chat_offer.py), and its receivers from outside the thread stay marked. False when another is being written.
    function composeProposed(offer) {
        if (composeWin.visible) { oneAtATime(); win.say("Send or close the message you are writing first"); return false }
        composer.start("Reply", offer.fields)
        composer.replyId = offer.message
        composer.outside = offer.outside
        composer.failed = false
        composer.status = "Claude wrote this: read it before sending"
        showCompose()
        nm.show(offer.thread, m => { if (composeWin.visible && composer.replyId === offer.message) warnTwins(m, offer.message, "") })
        return true
    }
    // A draft, or a message back from the outbox, whose reply Claude had proposed: the receivers it added are still marked,
    // and it isn't sent before that is known (Strangers.qml)
    // The thread read for a resumed draft can lack the message it answers: opening the thread marks it read, and
    // notmuch renaming that message's file (synchronize_flags) while `show` reads leaves it out (Claude's reply card
    // in CI, #5632). Asked by id, which opens no file: in the index, it is the reply's still.
    function answeredIndexed(answers) {
        const mine = composer.message
        nm.run(["count", "--exclude=false", nm.idQuery(answers)], t => {
            if (mine === composer.message && parseInt(t) > 0) composer.replyId = answers
        })
    }
    function markOutside(inReplyTo) {
        const mine = composer.message, answers = (inReplyTo || "").replace(/[<>\s]/g, "")
        if (!answers) return
        composer.unsure.checking = true
        nm.nightmail(["chat", "outside", answers], t => {
            if (mine !== composer.message) return
            composer.unsure.checking = false
            try { composer.outside = JSON.parse(t).outside } catch (e) { composer.unsure.unknown = true }
        })
    }
    // The messages of the thread the keys act on (the one selected, or the one the list stands on), which needn't be the
    // ones on show (Reading.messagesOf); then isn't called if something else was asked for before they came
    function withThread(then) {
        if (win.operations.busy()) return
        const ts = win.targets()
        if (ts.length > 1) { win.say("Select one thread for that"); return }
        if (!ts.length) return
        const mine = ++asked
        win.mailReading.messagesOf(ts[0], m => {
            if (mine !== asked) return
            if (!m.length) { win.say("That thread has changed: try again in a moment"); win.reload(true); return }
            then(m)
        })
    }
    // A reply whose message has another draft answering it, or a reply already sent, says so in the writing window
    // before it goes (twins.js, #3625): two versions once reached the sender that way.
    function warnTwins(all, answers, self) {
        const w = Twins.warning(Twins.twins(all, answers, self), ts => win.fullDate(ts))
        if (w) { composer.failed = true; composer.status = w }
    }
    // Files from outside (`nightmail new FILE…`, Files' m): a new message with them attached. A message already being
    // written takes them instead, as a drop on its window would: the writing window holds one message, and dropping the
    // files would lose them without a word. Answers the writing window's title, for the command to bring it forward.
    function composeFiles(paths) {
        if (!known) { queue = queue.concat([() => composeFiles(paths)]); return newTitle }
        if (!composeWin.visible) return composeNew({ attachments: paths })
        composer.attach(paths)
        return composer.heading
    }
    // `nightmail new` and mailto: links, also answering the title
    readonly property string newTitle: "New message"
    function composeNew(fields) { compose("new", null, fields); return composeWin.visible ? composer.heading : newTitle }
    // The addresses to complete from are read again each time, so the newest are there.
    function showCompose() {
        asked++; used = true
        composeWin.opening = true; composeWin.visible = true
        win.book.load()
        nm.addresses(list => composer.book = win.book.merge(list.filter(a => !win.accounts.some(x => x.address === a.address))))
    }
    // The thread's draft (the one with id, else the newest), if it has one.
    function draft(msgs, id) {
        const ds = msgs.filter(m => m.draft)
        return id ? ds.find(m => m.id === id) : ds.pop()
    }
    // Enter in the list, a double click: the thread's draft written on, or the thread opened, by then()
    function enter(then) {
        const t = win.threads[win.current]
        if (!t || win.mailReading.turning) return
        const mine = ++asked
        win.mailReading.messagesOf(t, m => {
            if (mine !== asked || !win.mailReading.isCurrent(t.thread)) return
            if (draft(m)) compose("resume", m); else then()
        })
    }

    // Claude writes the reply (Compose.qml asks): the desktop's Claude writes card opens in the middle of the writing
    // window and runs compose.py through `nightmail claude-draft`: the thread up to the message answered with the
    // draft, or the selected text alone. Its Enter comes back through claudeAnswer().
    function suggest(request) {
        const m = composer.message
        nm.nightmail(["ask-claude", composeWin.title, JSON.stringify(request)],
                     t => { if (t.trim() && m === composer.message) { try { composer.failed = true; composer.status = JSON.parse(t).error } catch (e) {} } })
    }

    // Send closes the writing window at once; the message goes in the background (Outbox.qml).
    function sendMail(f) { leave("send", f) }
    // The outbox has the message on disk before its window is gone, and starts on it once a save under way has answered:
    // it replaces the newest copy in Drafts, not the one before it.
    // Once per opening (done): a key pressed twice while Mail was busy reaches the window after the first has closed it, as
    // Qt still hands it its keys, and the message was sent twice, or left two drafts (#6214).
    function leave(what, f) {
        if (composeWin.done) return
        const id = outbox.add(what, f, composer.heading, composer.replyId, composer.forwardId)
        composeWin.done = true; composeWin.visible = false
        autosave.after(copy => outbox.start(id, copy))
    }

    // ⌘S, or closing a message saved before: the copy in Drafts is replaced with this one (AutoSave.qml keeps the
    // saves in order, so it is the newest copy). One closed as it was saved or opened isn't written again: a draft made
    // in another app stays as that app wrote it (#4711).
    function saveDraft(f, close) {
        if (composeWin.done) return         // a second key, as in leave()
        if (close) {
            if (!f.draft_id || composer.copies.length || autosave.gone || autosave.busy || autosave.snap() !== autosave.saved) { leave("save", f); return }
            composeWin.done = true; composeWin.visible = false
            composeEnded()
            return
        }
        autosave.write(f, (r, here) => {
            if (!here) { if (r.error) win.say("Not saved in Drafts: " + r.error, { danger: true }) }
            else {
                composer.failed = !!(r.error || r.warning)
                composer.status = r.error || r.warning || "Saved in Drafts"
            }
            if (!r.error) win.reload(true)
        })
    }
    // A failed job of the outbox back into the writing window; false when it can't be taken, and stays where it is.
    // byItself: a message that couldn't be saved as it closed, which nobody asked for
    function take(job, byItself) {
        if (leaving) return false
        if (composeWin.visible) { if (!byItself) oneAtATime(); return false }
        composer.start(job.heading, job.f)
        composer.replyId = job.replyId; composer.forwardId = job.forwardId
        composer.failed = true; composer.status = job.error
        markOutside(job.f.in_reply_to)
        showCompose()
        // Not in Drafts: nothing of it counts as saved, so closing saves it, and so does AutoSave in a moment
        if (!job.kept) { autosave.saved = ""; autosave.edited() }
        return true
    }

    // Esc twice, or closing with nothing written: what was written goes, with its copy saved while writing.
    function dismissCompose() {
        if (composeWin.done) return
        // Its copies, also one of a save under way or whose answer never came (a reload). What the user saved stays: ⌘S's,
        // or the one a save while writing has put in its place since
        const auto = composer.copies.every(c => c.auto) && (composer.draftId === "" || composer.autoSaved)
        const gone = auto ? [composer.draftId].concat(composer.copies.map(c => c.id)).filter(id => id) : []
        outbox.release()
        throwing = throwing.concat(gone)
        composeWin.done = true; composeWin.visible = false
        autosave.after(() => { if (gone.length) throwAway(gone); else composeEnded() })
    }
    // The copies being thrown away, kept over a reload (MailKeep.qml), which would cut it off. One that was never made, or
    // replaced since, isn't found, and that is all right
    property var throwing: []
    function throwAway(ids) {
        for (const id of ids) nm.nightmail(["discard", id], () => {
            throwing = throwing.filter(t => t !== id)
            if (!throwing.length) { win.reload(true); composeEnded() }
        })
    }

    // Ctrl+Q, and `nightmail restart` and `quit` (now): the windows close as they do one by one, so what is written is
    // saved, and Mail quits once nothing is under way. now: a message that can't be saved stays in the outbox for the
    // next Mail, as the window wouldn't be there for long.
    property bool leaving: false
    function quit(now) {
        leaving = now
        if (now) keeper.leave(); else keeper.close()        // asked to (a restart), or the user's own close (AppPlace)
        composeWin.visible = false      // ComposeWindow saves it, as on ⌘W
        win.visible = false
        if (!now) outbox.leave()
        used = true
        composeEnded()
    }
    // Without its windows Mail quits, once what it saves, sends, moves and throws away is done (or failed, and waits in Drafts
    // or the outbox). Not before a window has been in use: started for a message alone, it has none until it is asked.
    property bool used: false
    property var quitting: () => Qt.quit()      // shell.qml: once what is written to Claude is on the disk (AppDraft)
    function composeEnded() {
        if (used && !win.visible && !composeWin.visible && autosave.idle && !throwing.length && !outbox.busy && !win.operations.steps.working && !queue.length && win.settingsSaved() && !AppDrags.on) quitting()
    }
    // A thread or an attachment dragged out goes on though its window closed, and Mail with it (#6348). Once out of the
    // drag's own handler, as Mail may quit on it
    readonly property Connections dragged: Connections {
        target: AppDrags
        function onOnChanged() { if (!AppDrags.on) Qt.callLater(composeEnded) }
    }
    // Asked for nothing (a reload while the last message went): no process is left without a window
    readonly property Timer unused: Timer {
        interval: 10000
        running: !used && !win.visible
        onTriggered: { used = true; composeEnded() }
    }
}

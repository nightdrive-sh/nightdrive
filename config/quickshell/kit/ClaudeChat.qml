import QtQuick
import Quickshell
import qs
import "ClaudePasted.js" as Pasted

// An app's own Claude beside its work (Story's #4117, Forge's #4626): ClaudeThread over the app's chat command, which is
// Tasks' `tasks chat` with the app's key, folder and rules (plugins/tasks/lib/chat.py). One conversation per `where`,
// kept across closing and opening the window. What is written goes to it at once, faint until it has it, Queued while a
// turn runs (ClaudeOutbox); Stop while it works, ⋯ New conversation, and the robot hides the pane (⌘J too, field or not): the lit one of
// ClaudeButton, which stands in the same corner of the window while it is hidden (#5131), so there is no ✕. A FocusScope,
// so the window can tell when the keys are in it (activeFocus).
// Every app's is the same (#5131): ⌘J (SharedKeys' "claude") is turn(), which shows it with the keys in its field, and
// hides it while it shows (#5509); canArgs is the app's `chat can` (claude_chat.py), and without a Claude there is no button.
FocusScope {
    id: pane
    required property var c
    property var command: []              // the app's command (AppCli.command)
    property string failure: "That didn't work."
    property var chat: []                 // its arguments before show, say, stop, permit and new; [] when nothing is open
    property string where: ""             // the conversation's key in the outbox: the folder it works in
    // Options for say: what the app's command adds to the turn (Forge: its fields), or a function giving them as it goes
    property var sayWith: []
    function extra() { return typeof sayWith === "function" ? sayWith() : sayWith }
    // The same for an answer to its question, for an app whose window says what "this" is (Notes)
    property bool answerPlaced: false
    property var toast: null
    property string emptyTitle: ""
    property string emptyText: ""
    property string startHint: ""         // the field's hint before the first message
    property string hint: "Message Claude…"     // and after it
    // Before a line goes: a function (go) that calls go() once the app is ready (Notes: what is written is saved first)
    property var ahead: null
    property var canArgs: []              // the app's arguments that say whether there is a Claude; [] for always
    property bool can: canArgs.length === 0
    property string why: "Claude isn't here."
    // Asked as the window opens, and again by ⌘J while there is none: it may have been installed since
    function look(then) {
        if (!canArgs.length) { if (then) then(); return }
        asker.run(canArgs, d => {
            if (d) { can = d.can; why = d.why; canInfo = d }
            if (then) then()
        })
    }
    Component.onCompleted: look()
    // ⌘J, shown being whether the pane shows now: show(on) is called with whether it should. A toggle (#5509): shown,
    // it hides whether or not the keys are in its field, as ⌘J in the field only did before; hidden, it shows with them there
    function turn(shown, show) {
        if (can) show(!shown)
        else look(() => { if (can) show(true); else if (toast) toast.show(why) })
    }
    // What it proposes, for an app whose Claude does (`chat offers`): its ClaudeOfferCards (put in `over`), which ⇧Tab in
    // the field takes the keys to. Asked again as the conversation goes on, as each of its steps is a line there
    property Item offers: null
    property var proposed: []
    signal offersRead(var all)            // all that was answered: an app's own may say more (Mail)
    function readOffers() {
        const was = open
        if (!was) { proposed = []; return }
        offersCli.run(chat.concat(["offers"]), d => { if (d && open === was) { proposed = d.offers; offersRead(d) } })
    }
    onInfoChanged: if (offers) readOffers()
    Shortcut { sequence: "Shift+Tab"; enabled: !!pane.offers && pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: pane.offers.takeKeys() }
    // What Access says (an app that tells it, canInfo.read) may have changed since
    readonly property bool inFront: visible && Window.active
    onInFrontChanged: if (inFront && canInfo.read !== undefined) look()
    signal hide()
    signal leave()                        // Esc in the field: the keys back to the window
    property alias undoes: thread.undoes  // the window has an undo: undoAsked from the empty field (ClaudeThread)
    signal undoAsked(bool back)
    signal begin(string text)             // written while nothing is open: the app may make something for it to be about

    property var info: ({})               // chat show --json: session, running, ask, thread…
    readonly property var ask: info.running ? info.ask || null : null
    readonly property bool working: !!info.running && !ask
    property bool busy: false
    property alias draft: thread.draft    // what is written and not sent
    // Every conversation's message not sent, or not known to have gone, for the app's AppDraft (#5048): null when none
    readonly property var unsent: {
        const d = thread.allDrafts
        return Object.keys(d).length || outbox.unsent ? { drafts: d, outbox: outbox.unsent } : null
    }
    function putBack(saved) { thread.addDrafts(saved.drafts); outbox.restore(saved.outbox) }

    function focusField() { thread.focusField() }
    // The keys to the question card when one waits, else the field
    function focusForward() { thread.focusForward() }
    // The app's own names in Claude's replies as links (#4118): refs a RegExp of them (ClaudeReply.refs), a click openRef
    property var refs: null
    signal openRef(string id)
    property alias refTip: thread.refTip
    // What the app added, a card in the thread (ClaudeItemCard, #5469): how one looks (ref => {name, facts, picture,
    // glyph}, null once gone), and a click on it
    property alias itemLook: thread.itemLook
    signal openItem(string ref)
    property alias refsOnly: thread.refsOnly
    property alias over: thread.over
    property alias talks: thread.visible  // false: the conversation makes way for a page of the app's own (Mail's first time)
    readonly property alias typing: thread.typing      // the keys are in the field
    property var canInfo: ({})            // all that canArgs answered: an app's own may say more (Mail: what Access allows)
    // A picture pasted (⌘V) and files dropped go with the message, as in Tasks (#5528): the app's command's words before
    // its `chat paste` and `unpaste` (claude_chat.paste_command), which stand beside its `can` in every app (#5810); []
    // for none
    property var pasteArgs: canArgs.slice(0, -1)
    // Files to go with the next message, as if dropped on the field: false when they can't
    function takeFiles(paths) { return thread.takeFiles(paths) }
    // The window closes and keeps no draft (Files has no AppDraft): the pictures under its field go, or none would ever
    // delete them. By itself, as the window's own commands end with it
    function dropUnsent() {
        const files = []
        for (const k in thread.allDrafts) for (const f of thread.allDrafts[k].files || []) files.push(f.path)
        unpaste(files)
    }
    function unpaste(paths) {
        if (paths.length && pasteArgs.length) Quickshell.execDetached(command.concat(pasteArgs, ["unpaste", "--json", "--"], paths))
    }

    AppCli { id: offersCli; command: pane.command }
    AppCli { id: asker; command: pane.command }
    AppCli { id: cli; command: pane.command; failure: pane.failure }
    AppCli { id: pasteCli; command: pane.command.concat(pane.pasteArgs); failure: pane.failure }
    ClaudeOutbox { id: outbox }

    // Which conversation: the same arguments again (a new array) are the same one
    readonly property string open: chat.join("\n")
    // The conversation whose first read has come: until then the turning mark (#5060), not the empty pane's words
    property string readFor: ""
    onOpenChanged: { info = {}; readFor = ""; read() }
    function read() {
        const was = open, key = where
        if (!was) { info = {}; return }
        cli.run(chat.concat(["show", "--json"]), d => {
            if (open === was) readFor = was     // read, or failed: the pane says what it has
            if (d) outbox.seen(key, d.thread || [])
            // Only something new replaces it: a new model would put a conversation scrolled back at its end again
            if (d && open === was && JSON.stringify(d) !== JSON.stringify(info)) info = d
        })
    }
    // While it shows and has a session: its turns come in as they are written. watches: while it is hidden too as long as
    // a turn runs, for an app that shows elsewhere that Claude asks (ask): the question would wait unseen (#5070)
    property bool watches: false
    Timer { interval: 2500; repeat: true; running: !!pane.info.session && (pane.visible || pane.watches && !!pane.info.running); onTriggered: pane.read() }
    onVisibleChanged: if (visible) read()

    function send(text) {
        const key = where
        if (!open) { begin(text); return }
        // While its question waits, what is written answers it, as in Tasks
        if (ask && ask.tool === "AskUserQuestion") {
            const asked = (ask.input || {}).questions || []
            // The question shown is the one answered: by now it may ask another (#4705)
            if (asked.length === 1) permit(true, [text], "", ask.id || "")
            else permit(false, [], text, ask.id || "")
            return
        }
        busy = true
        const sent = outbox.add(key, text, info.thread || [])
        const to = chat
        ready(() => cli.run(to.concat(["say", "--json"], extra(), ["--", text]), (d, err) => {
            busy = false
            outbox.set(key, sent, d ? (d.queued ? "queued" : "sent") : "failed", err)
            read()
        }))
    }
    function ready(go) { if (ahead) ahead(go); else go() }
    // A queued message changed in its place (↑ in the field, #4052)
    function edit(old, text) {
        const key = where
        outbox.edit(key, old, text, info.thread || [])
        const to = chat
        ready(() => cli.run(to.concat(["say", "--json"], extra(), ["--replace=" + old, "--", text]), (d, err) => {
            // Failed: the new words come back to the field (#4773)
            if (!d) { outbox.editLost(key, old, text); if (toast) toast.show(err, { danger: true }); return }
            if (!d.replaced) {
                outbox.unedit(key, old, text)
                outbox.set(key, outbox.add(key, text, info.thread || []), d.queued ? "queued" : "sent")
                if (toast) toast.show("Claude had it already: sent as a new message")
            }
            read()
        }))
    }
    // request: the id of the ask answered (ClaudePermit), refused once it asks another (runs.answer, #4705)
    function permit(allow, chosen, said, request) {
        const key = where
        const answers = []                  // no flatMap in Quickshell's JavaScript
        for (const a of chosen || []) answers.push("--answer=" + a)    // = : an answer may begin with -
        if (said) answers.push("--say=" + said)
        if (request) answers.push("--request=" + request)
        const sent = said ? outbox.add(key, said, info.thread || [], { said: true, request: request })
                   : chosen && chosen.length ? outbox.answer(key, info.thread || [], ask, chosen, request) : 0
        const to = chat, placed = answerPlaced && answers.length > (request ? 1 : 0)
        const go = () => cli.run(to.concat(["permit", "--json"], placed ? extra() : [], answers, ["--", (allow === "session" ? "session" : allow ? "allow" : "deny")]), (d, err) => {
            if (sent) outbox.set(key, sent, d ? "sent" : "failed", err)
            else if (!d && toast) toast.show(err, { danger: true })
            if (!d) outbox.answerLost(key)      // the card's buttons work again (#4773)
            read()
        })
        if (placed) ready(go); else go()
    }
    function retry(line) {
        const again = outbox.again(where, line)
        // An answer goes again to the ask it was written for, never to the one waiting now (#4705)
        if (again.chosen) permit(true, again.chosen, "", again.request)
        // Words written for a question: to it, refused if another waits by now; with none waiting, a message
        else if (again.said && ask) permit(false, [], again.text, again.request)
        else send(again.text)
    }
    function stop() {
        cli.run(chat.concat(["stop", "--json"]), (d, err) => {
            if (!d && toast) toast.show(err, { danger: true })
            read()
        })
    }
    function newConversation() {
        cli.run(chat.concat(["new", "--json"]), (d, err) => {
            if (!d) { if (toast) toast.show(err, { danger: true }); return }
            info = {}
            read()
            focusField()
            if (toast) toast.show("A new conversation: what you write starts it")
        })
    }

    ClaudeThread {
        id: thread
        anchors.fill: parent
        c: pane.c
        title: "Claude"
        lines: outbox.merged(pane.where, pane.info.thread || [])
        loading: pane.open !== "" && pane.readFor !== pane.open
        working: pane.working
        hasSession: !!pane.info.session
        emptyTitle: pane.emptyTitle
        emptyText: pane.emptyText
        hint: pane.info.session ? pane.hint : pane.startHint
        toast: pane.toast
        ask: pane.ask
        where: pane.where
        outbox: outbox
        // Where paste.py keeps them is the app's command's to say: this only says there is a place
        pasteCli: pane.pasteArgs.length ? pasteCli : null
        pasteWhere: pane.pasteArgs.length ? ["--list", "chat"] : []
        onSend: text => pane.send(text)
        onEdit: (old, text) => pane.edit(old, text)
        onAnswered: (allow, chosen, request) => pane.permit(allow, chosen, "", request)
        onRetry: line => pane.retry(line)
        onDiscard: line => {
            // One that never went (the outbox's own): nothing else names its pictures
            if (line.local && line.pending === "failed") pane.unpaste(Pasted.split(line.text).files.map(f => f.path))
            outbox.discard(pane.where, line)
        }
        onLeave: pane.leave()
        onUndoAsked: back => pane.undoAsked(back)
        refs: pane.refs
        onOpenRef: id => pane.openRef(id)
        onOpenItem: ref => pane.openItem(ref)
    }

    // Stop while a turn runs, ⋯ and the robot on the heading's line, as the PM pane's
    Row {
        anchors.right: parent.right; anchors.rightMargin: 10
        y: 9
        spacing: 4
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            rightPadding: 6
            text: pane.busy && !pane.info.session ? "Starting…"
                : pane.ask ? (pane.ask.tool === "AskUserQuestion" ? "Asks you" : "Waits for your OK") : ""
            font.family: pane.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: pane.ask && pane.ask.tool === "AskUserQuestion" ? pane.c.danger : pane.ask ? pane.c.warning : pane.c.dim
        }
        AppIconButton {
            c: pane.c
            visible: !!pane.info.running || (pane.info.background || []).length > 0
            glyph: "square-stop"; glyphSize: 14
            tip: pane.info.running ? "Stop" : "Stop what runs in the background"
            tipAlign: "right"
            onClicked: pane.stop()
        }
        AppIconButton {
            id: more
            c: pane.c
            visible: !!pane.info.session
            glyph: "ellipsis"; glyphSize: 16
            onClicked: moreMenu.open(more, [{ text: "New conversation", act: "new", glyph: "plus",
                detail: "This one ends; what you write starts another" }])
        }
        AppIconButton {
            c: pane.c
            glyph: "bot"; glyphSize: 16
            glyphColor: pane.c.primary; hoverGlyphColor: pane.c.primary
            tip: "Hide Claude"
            keys: "⌘J"
            tipAlign: "right"
            onClicked: pane.hide()
        }
    }
    AppMenu {
        id: moreMenu
        c: pane.c
        title: "Claude"
        search: false
        menuWidth: 340
        onPicked: item => { if (item.act === "new") pane.newConversation() }
    }
}

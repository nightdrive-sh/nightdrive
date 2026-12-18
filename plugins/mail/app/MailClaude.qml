import QtQuick
import Quickshell
import qs.kit

// Claude beside the thread (#5133): the kit's ClaudeChat over `nightmail chat` (lib/mail_chat.py), one conversation for
// Mail. What is written goes with what is on show: the account, the folder, the open thread, the picked ones and the search.
// What Claude reads is written by anyone, so assume that some mail steers it: it changes nothing itself, what it proposes
// waits in a card for the user's press (ClaudeOffers.qml), and in what it writes only threads are links (refsOnly).
ClaudeChat {
    id: pane
    required property var win
    required property var writer            // Writing.qml
    required property var ops               // Actions.qml
    signal openThread(string id)
    command: [Quickshell.shellDir + "/../bin/nightmail"]
    failure: "That didn't work: nightmail log says why."
    canArgs: ["chat", "can"]
    chat: can && !intro.visible ? ["chat"] : []
    where: "mail"
    watches: true
    refsOnly: true
    talks: !intro.visible
    sayWith: about
    emptyTitle: "Ask Claude about your mail"
    emptyText: "Which threads wait for your answer, what someone promised, where a receipt is, what a long thread says. "
               + "It can propose threads to archive and a reply: you accept, and you send. It deletes nothing."
    startHint: "Which of these wait for my answer?"
    onOpenRef: id => openThread(id.replace(/^thread:/, ""))
    refTip: id => {
        const t = known[id.replace(/^thread:/, "")]
        return t ? t.from.replace(/\s+/g, " ") + ": " + (t.subject || "(no subject)") : ""
    }

    // A reply Claude wrote and you took into the writing window, its card here (#5471): ref is ["reply", thread, message]
    // (lib/chat_offer.told). Its subject, and whom it answers while the conversation knows the thread; a click opens
    // the thread and its draft to write on, when it has one (sent or thrown away, the thread alone)
    itemLook: ref => {
        const r = replyRef(ref)
        if (!r) return undefined
        const t = known[r.thread]
        // The name alone where the sender has one ("Maija <maija@…>"): the card has room for little
        const who = t ? t.from.replace(/\s+/g, " ").replace(/^(.+?)\s*<[^<>]*>$/, "$1") : ""
        return { facts: [who ? "Reply to " + who : "Reply"], glyph: "reply" }
    }
    onOpenItem: ref => {
        const r = replyRef(ref)
        if (!r) return
        openThread(r.thread)
        win.mailReading.messagesOf({ thread: r.thread }, m => { if (writer.draft(m)) writer.compose("resume", m) })
    }
    function replyRef(ref) {
        let r
        try { r = JSON.parse(ref) } catch (e) { return null }
        return Array.isArray(r) && r.length === 3 && r[0] === "reply" && /^[0-9a-f]+$/.test(r[1]) ? { thread: r[1], message: r[2] } : null
    }

    // What Access says may have changed since (the intro sends the user there)
    readonly property bool inFront: visible && Window.active
    onVisibleChanged: if (visible) look()
    onInFrontChanged: if (inFront) look()

    // What a link leads to, as the index has it: a link's words are Claude's
    property var known: ({})

    function about() {
        const t = win.picked.length || win.listOnly ? null : win.threads[win.current]
        return ["--account=" + win.account.id, "--folder=" + win.folders[win.folder].dir, "--open=" + (t ? t.thread : ""),
                "--picked=" + win.picked.join(","), "--search=" + win.searcher.text]
    }
    // Into the pane: what must be answered first has the keys
    function takeKeys() { if (intro.visible) intro.forceActiveFocus(); else focusForward() }

    Shortcut { sequence: "Shift+Tab"; enabled: pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: cards.takeKeys() }

    readonly property alias offers: cards      // (tests)

    // What it has proposed and read: asked again as the conversation goes on, as each of its steps is a line there
    property var proposed: []
    property var counted: ({ threads: [], left: 0 })
    function readOffers() { cli.run(["chat", "offers"], d => { if (d) { proposed = d.offers; counted = d.read; known = Object.assign({}, known, d.threads) } }) }
    onInfoChanged: if (can) readOffers()
    AppCli { id: cli; command: pane.command }

    over: [
        ClaudeOffers {
            id: cards
            onLeave: pane.focusField()
            width: parent.width
            most: pane.height * 0.5
            c: pane.c
            win: pane.win
            offers: pane.proposed
            read: pane.counted
            running: pane.working
            acts: acts
            onDone: pane.readOffers()
            onOpenThread: id => pane.openThread(id)
        }
    ]
    OfferActs { id: acts; win: pane.win; ops: pane.ops; writer: pane.writer; command: pane.command }

    ClaudeIntro {
        id: intro
        // Until the user has said yes to it once, and whenever Access keeps mail from Claude
        visible: closed || !pane.win.settings.claudeChat
        closed: pane.canInfo.read === "no"
        asks: pane.canInfo.read === "ask"
        anchors.fill: parent
        z: -1                                   // the heading's robot stays over it
        c: pane.c
        onStart: { pane.win.setting("claudeChat", true); Qt.callLater(pane.focusField) }
        onLeave: pane.leave()
    }
}

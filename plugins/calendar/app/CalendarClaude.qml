import QtQuick
import Quickshell
import qs.kit

// Claude beside the calendar (#5132): the kit's ClaudeChat over `calendar chat` (lib/cal_chat.py), one conversation for
// Calendar. What is written goes with what is on show: the view, its days, the picked day and calendar. An invitation
// can put a stranger's words in an event, so assume that one steers Claude: it writes nothing itself. What it proposes
// shows in the calendar faint (Proposals.js) and in a card here (OfferCard.qml in the kit's ClaudeOfferCards), and only the user's press makes it
// (OfferActs.qml), with the calendar's own commands. No link in what it writes is followed (refsOnly).
ClaudeChat {
    id: pane
    required property var win
    command: [win.command]
    failure: "That didn't work: calendar log says why."
    canArgs: ["chat", "can"]
    chat: can && canInfo.read !== "no" ? ["chat"] : []
    where: "calendar"
    watches: true
    refsOnly: true
    sayWith: about
    // ⌘Z in the empty field is the window's: what was just accepted
    undoes: true
    onUndoAsked: back => { if (back) win.undo() }
    emptyTitle: canInfo.read === "no" ? "Claude can't read your calendar" : "Plan your week with Claude"
    emptyText: canInfo.read === "no" ? "Settings › Claude › Access › Calendar says No. Change it there to talk about your events here."
               : "Find free time, move or plan events, see what clashes. What it proposes shows faint in the calendar "
                 + "until you accept it; nothing is written before that."
    startHint: "Find three two-hour slots for work this week"

    // What Access says may have changed since
    readonly property bool inFront: visible && Window.active
    onVisibleChanged: if (visible) look()
    onInFrontChanged: if (inFront) look()

    function about() {
        const r = win.range.split(" ")
        return ["--view=" + win.view, "--day=" + win.day, "--from=" + (r[0] || ""), "--to=" + (r[1] || ""),
                "--calendar=" + ((win.sources[win.source] || {}).id || "")]
    }
    function takeKeys() { focusForward() }

    // ⇧Tab from the field: to the cards' keys, as Mail's
    Shortcut { sequence: "Shift+Tab"; enabled: pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: cards.takeKeys() }

    // The proposals that wait: asked again as the conversation goes on, as each of its steps is a line there
    property var proposed: []
    function readOffers() { cli.run(["chat", "offers"], d => { if (d) proposed = d.offers }) }
    onInfoChanged: if (can) readOffers()
    AppCli { id: cli; command: pane.command }
    readonly property alias offers: cards      // (the window's click on a proposal, tests)

    over: [
        ClaudeOfferCards {
            id: cards
            width: parent.width
            most: pane.height * 0.55
            c: pane.c
            offers: pane.proposed
            acts: acts
            cardType: Component { OfferCard { c: pane.c; win: pane.win } }
            onLeave: pane.focusField()
        }
    ]
    OfferActs { id: acts; win: pane.win; command: pane.command; onDone: pane.readOffers() }
}

import QtQuick
import qs
import qs.kit

// Claude beside the models before they are printed (#5403): the kit's ClaudeChat over `nightforge chat ID`
// (lib/model_chat.py), one conversation for each print, each set of marked ones, and each set of files dropped on it
// before they are added. What it is about follows the window: the page's print, the marked ones (two or more), else the
// picked row; files dropped here (or chosen with ⌘O while the keys are here) stay its subject until it is hidden. It has
// only its own three tools, and changes nothing: what it proposes is a card (ChoiceCard), and one press takes it to the
// page (`chat ID accept`), where Print is still the user's.
ClaudeChat {
    id: pane
    required property var app               // the window: pageOpen, openPrint()
    required property var store
    required property var draft
    required property var marks
    command: store.command
    failure: store.failure
    canArgs: ["chat", "can"]
    chat: subject ? ["chat", subject.id] : []
    where: subject ? subject.id : ""
    watches: true
    refsOnly: true

    property var files: []                  // paths dropped or chosen: the conversation is about them until it hides
    property var subject: null              // `chat open`'s answer: { id, key, kind, items: [{ n, name }] }
    readonly property bool shown: visible
    readonly property var names: subject ? subject.items.map(i => i.name) : []
    emptyTitle: !subject ? "Pick a model" : subject.kind === "files" ? "Talk them over before they are added"
              : names.length > 1 ? "Talk about the " + names.length + " together" : "Talk about " + names[0]
    emptyText: !subject ? "Claude talks about the print picked in the library or open on its page, or the ones you mark."
             : subject.kind === "files" ? "Does it fit, which material, which way up, does it need supports. Claude then proposes how to add them; nothing is added before you accept."
             : "Does it fit, will PLA hold, which way up, does it need supports. What Claude proposes comes as a card; nothing changes before you accept it, and printing stays yours."
    startHint: subject && names.length > 1 ? "Do they fit on one plate?" : "Will PLA hold this in a car?"

    // What it should be about now, as `chat open` takes it
    function wanted() {
        if (files.length) return ["--file"].concat(files)
        if (app.pageOpen && draft.printId) return [draft.printId]
        if (marks.count > 1) return marks.prints.map(p => p.id)
        // A group's row: its parts together (#5455)
        return marks.idsOf(store.current)
    }
    readonly property string wants: visible ? JSON.stringify(wanted()) : ""
    onWantsChanged: follow.restart()
    property string held: ""                // a page opened by an accept: the conversation stays until the user moves on
    property bool holding: false
    Timer {
        id: follow
        interval: 200
        onTriggered: {
            if (!pane.wants) return
            if (pane.holding) { pane.holding = false; pane.held = pane.wants; return }
            if (pane.wants === pane.held) return
            pane.held = ""
            pane.reopen()
        }
    }
    function reopen() {
        const w = JSON.parse(wants || "[]")
        if (!w.length) { subject = null; return }
        opener.run(["chat", "open", "--json"].concat(w), d => {
            if (d && JSON.stringify(wanted()) === JSON.stringify(w)) subject = d
        })
    }
    function talkAbout(paths) { files = paths; held = ""; follow.restart() }
    onShownChanged: if (!shown && files.length) { files = []; subject = null }
    AppCli { id: opener; command: pane.command; failure: pane.failure }

    // The proposals that wait, asked again as the conversation goes on
    property var proposed: []
    function readOffers() {
        const id = subject ? subject.id : ""
        if (!id) { proposed = []; return }
        cli.run(["chat", id, "offers"], d => { if (d && subject && subject.id === id) proposed = d.offers })
    }
    onInfoChanged: readOffers()
    onSubjectChanged: readOffers()
    AppCli { id: cli; command: pane.command; failure: pane.failure }
    property string accepting: ""
    readonly property alias offers: cards      // (tests)
    QtObject {
        id: acts
        readonly property string busy: pane.accepting
        function accept(offer) {
            if (pane.accepting) return
            pane.accepting = offer.id
            const id = pane.subject.id
            cli.run(["chat", id, "accept", offer.id], (d, err) => {
                pane.accepting = ""
                pane.readOffers()
                if (!d) { if (pane.toast) pane.toast.show(err, { danger: true }); return }
                pane.store.refresh()
                if (d.open && pane.app.pageOpen && pane.draft.printId === d.open) pane.draft.open(d.open)
                else if (d.open) { pane.holding = true; pane.app.openPrint(d.open) }
                if (pane.toast) pane.toast.show(d.notes.length ? d.notes.join(". ")
                    : offer.kind === "files" ? (d.prints.length === 1 ? "Added to the library" : "Added " + d.prints.length + " to the library")
                    : d.left && d.left.length ? "Left for the next plate: " + d.left.join(", ")
                    : d.open ? "On its page: print it when you are ready" : "Changed " + d.prints.length + " prints")
            })
        }
        function drop(offer) { cli.run(["chat", pane.subject.id, "drop", offer.id], () => pane.readOffers()) }
    }
    function takeKeys() { focusForward() }
    // ⇧Tab from the field: to the card's buttons, as Calendar's and Mail's
    Shortcut { sequence: "Shift+Tab"; enabled: pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: cards.takeKeys() }
    // ⌘O while the keys are here: files to talk about before they are added
    Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: pane.visible && pane.activeFocus; onActivated: picker.open() }
    FilePicker { id: picker; onChosen: paths => pane.talkAbout(paths) }

    over: [
        Text {
            visible: pane.subject !== null
            width: parent.width
            leftPadding: 4; bottomPadding: 6
            elide: Text.ElideRight; textFormat: Text.PlainText
            text: pane.subject ? (pane.subject.kind === "files" ? "About the files: " : "About ") + pane.names.join(", ") : ""
            font.family: pane.c.font; font.pixelSize: Theme.size.small
            color: pane.c.dim
        },
        ClaudeOfferCards {
            id: cards
            width: parent.width
            most: pane.height * 0.55
            c: pane.c
            offers: pane.proposed
            acts: acts
            cardType: Component { ChoiceCard { c: pane.c; store: pane.store } }
            onLeave: pane.focusField()
        }
    ]

    // Model files dropped on it: talked over before they are added (the window's own drop adds them at once)
    DropArea {
        id: dropper
        anchors.fill: parent
        keys: ["text/uri-list"]
        onDropped: e => {
            const paths = e.urls.map(u => u.toString()).filter(u => u.startsWith("file://")).map(u => decodeURIComponent(u.slice(7)))
            if (!paths.length) return
            e.accept(Qt.CopyAction)
            pane.talkAbout(paths)
        }
        Rectangle {
            anchors.fill: parent; anchors.margins: 4
            visible: dropper.containsDrag
            radius: 12
            color: pane.c.scrim
            border.width: 2; border.color: pane.c.primary
            Text {
                anchors.centerIn: parent
                width: parent.width - 40
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: "Talk it over with Claude before adding it"
                font.family: pane.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
                color: pane.c.title
            }
        }
    }
}

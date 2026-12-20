import QtQuick
import qs
import qs.kit
import "kit/ClaudePasted.js" as Pasted

// Claude beside the models before they are printed (#5403): the kit's ClaudeChat over `nightforge chat ID`
// (lib/model_chat.py), one conversation for each print, each set of marked ones, and each set of files dropped on it
// before they are added. What it is about follows the window: the page's print, the marked ones (two or more), else the
// picked row; files dropped here (or chosen with ⌘O while the keys are here) stay its subject until it is hidden. It has
// only its own tools, and changes nothing: what it proposes is a card (ChoiceCard), and one press takes it to the
// page (`chat ID accept`), where Print is still the user's. What an accept added (files, a plate) is a card in the
// conversation where it was proposed (#5469, the kit's ClaudeItemCard): its picture, name, size and print time, a click
// opening its page. A print added by files talked over opens their conversation on its page, while it has none of its
// own (#5475: `chat open` gives it).
ClaudeChat {
    id: pane
    required property var app               // the window: pageOpen, openPrint()
    required property var store
    required property var draft
    required property var marks
    required property var joiner            // JoinPrints: a join accepted ends as the window's does (#5495)
    command: store.command
    failure: store.failure
    canArgs: ["chat", "can"]
    chat: subject ? ["chat", subject.id] : []
    where: subject ? subject.id : ""
    watches: true
    refsOnly: true
    // A picture pasted or a file dropped that isn't a model goes with the message (#5528): `nightforge chat paste`
    pasteArgs: ["chat"]

    property var files: []                  // paths dropped or chosen: the conversation is about them until it hides
    property var subject: null              // `chat open`'s answer: { id, key, kind, items: [{ n, name }] }
    property string group: ""               // the group's name when the subject is a group's row (#5455)
    readonly property bool shown: visible
    readonly property var names: subject ? subject.items.map(i => i.name) : []
    emptyTitle: !subject ? "Pick a model" : subject.kind === "files" ? "Talk them over before they are added"
              : names.length > 1 ? "Talk about the " + names.length + " together" : "Talk about " + names[0]
    emptyText: !subject ? "Claude talks about the print picked in the library or open on its page, or the ones you mark."
             : subject.kind === "files" ? "Does it fit, which material, which way up, does it need supports. Claude then proposes how to add them; nothing is added before you accept."
             : "Does it fit, will PLA hold, which way up, does it need supports. What Claude proposes comes as a card; nothing changes before you accept it, and printing stays yours."
    // The field names what it is about (#5465): a print's name, a group's, else how many; no line above it
    readonly property string about: !subject ? "" : subject.kind === "files" ? (names.length > 1 ? names.length + " files" : names[0])
                                   : group ? group : names.length > 1 ? names.length + " prints" : names[0]
    startHint: about ? "Ask about " + about : "Message Claude…"
    hint: startHint

    // What it should be about now, as `chat open` takes it
    function wanted() {
        if (files.length) return ["--file"].concat(files)
        if (app.pageOpen && draft.printId) return [draft.printId]
        if (marks.count > 1) return marks.prints.map(p => p.id)
        // A group's row: its parts together (#5455)
        return marks.idsOf(store.current)
    }
    // The group whose row wanted() took, as `chat open` knows only its parts
    function groupOf() {
        const p = store.current
        return files.length || (app.pageOpen && draft.printId) || marks.count > 1 || !p || p.kind !== "group" ? "" : p.name
    }
    // Files dropped with models, which go with the message: given to the field once the conversation is theirs, so
    // they stay with it rather than with the one before
    property var carry: []
    function take(d, g) {
        group = g; subject = d
        if (!carry.length) return
        const c = carry
        carry = []
        Qt.callLater(() => takeFiles(c))
    }
    readonly property string wants: visible ? JSON.stringify(wanted()) : ""
    onWantsChanged: follow.restart()
    property string held: ""                // a page opened by an accept: the conversation stays until the user moves on
    property bool holding: false            // the next wants is the accept's own: held, not opened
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
        if (!w.length) { take(null, ""); return }
        const g = groupOf()
        opener.run(["chat", "open", "--json"].concat(w), d => {
            if (d && JSON.stringify(wanted()) === JSON.stringify(w)) take(d, g)
            else if (!d) carry = []
        })
    }
    function talkAbout(paths) {
        const was = wants
        files = paths; held = ""
        if (wants === was && carry.length) { const c = carry; carry = []; takeFiles(c) }     // the one open already
        follow.restart()
    }
    // Shown again, it opens what the window shows then: a hold from before it hid would keep it on nothing (#5464)
    onShownChanged: {
        if (shown) return
        holding = false; held = ""
        if (files.length) { files = []; take(null, "") }
    }
    // Written while it is about nothing (#5464): the kit's ClaudeChat asks the app to begin. It goes to what the window
    // shows, opened now (follow's 200 ms may not have come yet); with nothing there, the words come back to the field
    // and a line says why, never lost without a word
    onBegin: text => {
        const w = wanted(), g = groupOf()
        const said = Pasted.split(text)       // the pictures under the field again, not their lines in it
        const back = () => Qt.callLater(() => putBack({ drafts: { [where]: { text: said.text, files: said.files } } }))
        if (!w.length) {
            back()
            if (toast) toast.show("Pick a model first: Claude talks about the print picked or open on its page")
            return
        }
        opener.run(["chat", "open", "--json"].concat(w), d => {
            if (!d) { back(); return }
            take(d, g)
            send(text)
        })
    }
    AppCli { id: opener; command: pane.command; failure: pane.failure }

    // A print the conversation added, as its card shows it (ClaudeItemCard): null once it is gone from the library;
    // before the library is read, its title alone (undefined), never "No longer here" for a print that is there
    itemLook: ref => {
        if (!store.loaded) return undefined
        const p = store.find(ref)
        if (!p) return null
        return { name: p.name, picture: p.picture || "", glyph: "box",
                 facts: [p.size ? p.size.map(n => Math.round(n)).join(" × ") + " mm" : "",
                         p.estimate ? store.duration(p.estimate.seconds) : ""] }
    }
    // Its page, the conversation staying here as after an accept: the card was clicked in it
    onOpenItem: ref => {
        if (!store.find(ref)) return
        holding = true
        app.openPrint(ref)
        follow.restart()
    }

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
            const id = pane.subject.id, wasFiles = pane.subject.kind === "files"
            cli.run(["chat", id, "accept", offer.id], (d, err) => {
                pane.accepting = ""
                pane.readOffers()
                if (!d) { if (pane.toast) pane.toast.show(err, { danger: true }); return }
                if (d.split) { pane.splitDone(d); return }
                if (d.join) { pane.holding = true; pane.joiner.done(Object.assign({ id: d.open, notes: d.notes }, d.join)); follow.restart(); return }
                if (d.material) { pane.materialDone(d.material); return }
                pane.store.refresh()
                // A material's values for every print (#5491): its rows, and the open page sliced with them
                if (d.defaults) { pane.store.readMaterials(); if (pane.app.pageOpen && d.open !== pane.draft.printId) pane.draft.sliceAgain() }
                // Files once added are prints: no longer the subject for good, which kept it on them whatever the
                // window showed. The conversation stays theirs until the user moves on (#5464)
                if (wasFiles && d.prints.length) { pane.files = []; pane.holding = true }
                if (d.open && pane.app.pageOpen && pane.draft.printId === d.open) pane.draft.open(d.open)
                else if (d.open) { pane.holding = true; pane.app.openPrint(d.open) }
                // What it wants now may be what it wanted already (the row picked was the one opened): the hold takes
                // it anyway, never left to swallow the user's next move, or a later show of the pane (#5464)
                if (pane.holding) follow.restart()
                if (pane.toast) pane.toast.show(d.notes.length ? d.notes.join(". ")
                    : d.defaults && !d.prints.length ? "Changed " + pane.store.materialName(d.defaults) + " for every print"
                    : offer.kind === "files" ? (d.prints.length === 1 ? "Added to the library" : "Added " + d.prints.length + " to the library")
                    : d.left && d.left.length ? "Left for the next plate: " + d.left.join(", ")
                    : d.open ? "On its page: print it when you are ready"
                    : "Changed " + d.prints.length + " prints")
            })
        }
        function drop(offer) { cli.run(["chat", pane.subject.id, "drop", offer.id], () => pane.readOffers()) }
    }
    // A split made (#5490), or a cut (#5496): the whole's page closed, as it is in the trash, and its group's list open once the library
    // has it. The conversation stays, with the parts' cards, until the user moves on. Undo brings the whole back and
    // sends the parts to the trash
    function splitDone(d) {
        const s = d.split
        app.gone(s.was.id)
        holding = true
        store.groupNext = s.group
        store.refresh()
        follow.restart()
        if (toast) toast.show((s.cut ? "Cut " + s.was.name + " in two" : "Split " + s.was.name + " into " + d.prints.length + " prints")
                              + ", as the group " + s.group
                              + (d.notes.length ? ". " + d.notes.join(". ") : ""), { action: "Undo", run: () => {
            // The parts go only once the whole is back: a restore that failed leaves them, never both in the trash
            store.act(["restore", s.trashed], () => {
                store.show(s.was.id)
                for (const id of d.prints) store.act(["trash", id])
            })
        } })
    }
    // A material of the user's own made, renamed or deleted (#5527): the rows and the open page read again, as a
    // delete moves its prints back to its base
    function materialDone(m) {
        store.readMaterials()
        store.refresh()
        if (app.pageOpen && draft.printId) draft.open(draft.printId)
        if (toast) toast.show(m.action === "new" ? "Made " + m.name + ": pick it as a print's material"
            : m.action === "rename" ? "Renamed " + m.was + " to " + m.name
            : "Deleted " + m.name + (m.moved ? ": " + (m.moved === 1 ? "1 print" : m.moved + " prints") + " back in "
                                     + store.materialName(m.base) : ""))
    }
    function takeKeys() { focusForward() }
    // ⇧Tab from the field: to the card's buttons, as Calendar's and Mail's
    Shortcut { sequence: "Shift+Tab"; enabled: pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: cards.takeKeys() }
    // ⌘O while the keys are here: files to talk about before they are added
    Shortcut { sequences: ["Ctrl+O", "Meta+O"]; enabled: pane.visible && pane.activeFocus; onActivated: picker.open() }
    FilePicker { id: picker; onChosen: paths => pane.talkAbout(paths) }

    over: [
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

    // Model files dropped on it: talked over before they are added (the window's own drop adds them at once). Pictures
    // (where it goes) go with the message, and `chat paste` refuses other files, which it couldn't open: a drag with no model falls to the field's drop under this
    // one (ClaudeFileDrop), and one with both gives those to it (#5528)
    readonly property var modelFile: /\.(stl|3mf|obj|step|stp|zip)$/i
    function paths(e) { return e.urls.map(u => u.toString()).filter(u => u.startsWith("file://")).map(u => decodeURIComponent(u.slice(7))) }
    DropArea {
        id: dropper
        anchors.fill: parent
        keys: ["text/uri-list"]
        onEntered: e => { if (!pane.paths(e).some(p => pane.modelFile.test(p))) e.accepted = false }
        onDropped: e => {
            const all = pane.paths(e), models = all.filter(p => pane.modelFile.test(p))
            if (!models.length) return
            e.accept(Qt.CopyAction)
            const others = all.filter(p => !pane.modelFile.test(p))
            pane.carry = others
            pane.talkAbout(models)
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

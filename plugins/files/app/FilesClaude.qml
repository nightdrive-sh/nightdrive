import QtQuick
import Quickshell
import qs.kit
import "Format.js" as Format

// Claude beside the files (#5154): the kit's ClaudeChat over `files chat` (lib/files_chat.py), one conversation for
// Files, which every window shows. What is written goes with what this window has open: its folder, what is selected
// (marked, else the picked row) and the file in Quick Look, and the line over the field says which (FilesClaudeAbout).
// A file's text can be anyone's, so assume that one steers Claude: it changes nothing itself. What it proposes (moves,
// renames, trash, pictures converted) shows in a card here (FileOfferCard.qml in the kit's ClaudeOfferCards), and only
// the user's press makes it (FileOfferActs.qml), as Files' own change with its Undo. No link in what it writes is
// followed (refsOnly).
ClaudeChat {
    id: pane
    required property var win
    command: [Quickshell.shellDir + "/../bin/files"]
    failure: "That didn't work: files log says why."
    canArgs: ["chat", "can"]
    chat: can && canInfo.read !== "no" ? ["chat"] : []
    where: "files"
    watches: true
    refsOnly: true
    sayWith: about
    // ⌘Z in the empty field is the window's: what was just accepted, or any change before it
    undoes: true
    onUndoAsked: back => { if (back) win.ops.undo() }
    // The proposals' cards take the empty pane's room: its words would show through behind them
    emptyTitle: proposed.length ? "" : canInfo.read === "no" ? "Claude can't read your files" : "Ask Claude about your files"
    emptyText: proposed.length ? "" : canInfo.read === "no" ? "Settings › Claude › Access › Apps and files says No. Change it there to talk about your files here."
               : "What is open and selected goes with each message. Ask what a file says, find one, or tidy a folder: "
                 + "moves, renames, the trash and pictures converted come as proposals you accept, and Undo takes "
                 + "them back."
    startHint: "Which of these is the newest contract?"

    // What Access says may have changed since
    readonly property bool inFront: visible && Window.active
    onVisibleChanged: if (visible) { look(); readOffers(); looks.refresh() }
    onInFrontChanged: if (inFront) look()

    // The paths that go along: never from the trash or inside an archive, whose paths aren't files on the disk
    readonly property bool hasFiles: !win.trashShown && !win.inArchive
    readonly property string folder: hasFiles ? win.path : ""
    // Only what is marked counts as selected: outside the folders Claude can use, selecting is attaching, and the
    // cursor's row (a folder opens on its first) isn't a choice. That row goes as picked, named but not attached
    readonly property var selected: hasFiles ? win.marked.map(r => r.path) : []
    readonly property string picked: hasFiles && !win.marked.length && win.picked ? win.picked.path : ""
    readonly property string looked: hasFiles && win.quick.open && win.quick.file ? win.quick.file.path : ""
    function about() {
        return ["--folder=" + folder, "--selected=" + JSON.stringify(selected.slice(0, 50)), "--look=" + looked, "--picked=" + picked]
    }
    function takeKeys() { focusForward() }

    // ⇧Tab from the field: to the cards' keys, as Calendar's and Mail's
    Shortcut { sequence: "Shift+Tab"; enabled: pane.visible && pane.activeFocus && pane.typing && pane.proposed.length > 0; onActivated: cards.takeKeys() }

    // The proposals that wait: asked again as the conversation goes on, as each of its steps is a line there
    property var proposed: []
    function readOffers() { cli.run(["chat", "offers"], d => { if (d) proposed = d.offers }) }
    onInfoChanged: if (can) readOffers()
    AppCli { id: cli; command: pane.command }
    readonly property alias offers: cards      // (tests)

    over: [
        ClaudeOfferCards {
            id: cards
            width: parent.width
            most: pane.height * 0.55
            c: pane.c
            offers: pane.proposed
            acts: acts
            cardType: Component { FileOfferCard { c: pane.c; win: pane.win; progress: acts.progress } }
            onLeave: pane.focusField()
        },
        FilesClaudeAbout {
            id: aboutLine
            width: parent.width
            c: pane.c
            command: pane.command
            shown: pane.visible
            folder: pane.folder
            selected: pane.selected
            looked: pane.looked
            picked: pane.picked
            home: pane.win.home
        }
    ]
    FileOfferActs { id: acts; win: pane.win; command: pane.command; onDone: { pane.readOffers(); looks.refresh() } }

    // What an accept made, a card each in the conversation (#5471): a folder opens itself, a file its folder with it
    // picked
    itemLook: ref => looks.look(ref)
    onOpenItem: ref => {
        const i = looks.known[ref]
        if (!i) return
        if (i.dir) win.go(ref, ""); else win.go(Format.parent(ref), ref)
    }
    FilesClaudeLooks { id: looks; command: ["python3", "-I", pane.win.helper]; home: pane.win.home }
}

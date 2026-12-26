import QtQuick
import qs.kit

// A right click on a folder in the sidebar (#6069): whether Claude uses its notes without asking, a switch. On asks once,
// saying what it means; off doesn't. A folder inside an allowed one shows whose permission it has, which is taken away there.
Item {
    id: root
    required property QtObject c
    required property ClaudeFolders claude
    property Item behind: null
    property string path: ""
    signal message(string text)
    signal closed()                         // the question is gone: the keys go back

    function openAt(item, pos, folder) {
        path = folder
        const from = claude.from(folder)
        const above = claude.paths.find(p => folder.startsWith(p + "/")) || ""
        menu.openAt(item, pos, [{
            glyph: "bot", text: "Claude: full access", checked: from !== "",
            note: above ? "Comes from " + above + ", the folder above"
                : from ? "Reads, changes and trashes its notes without asking" : "Asks as Settings › Claude › Access says"
        }], -1)
    }
    function toggle() {
        const above = claude.paths.find(p => path.startsWith(p + "/")) || ""
        if (claude.paths.indexOf(path) >= 0) claude.set(path, false)
        else if (above) root.message("It comes from " + above + ": take it away there")
        else ask.visible = true
    }

    AppMenu {
        id: menu
        c: root.c
        search: false
        menuWidth: 340
        onPicked: root.toggle()
    }
    AppConfirm {
        id: ask
        visible: false
        parent: root.parent
        c: root.c
        behind: root.behind
        question: "Let Claude use " + root.path + " without asking?"
        detail: "Every Claude session then reads, writes, changes and trashes the notes in it and in the folders inside it "
                + "without a card. Each change has its Undo."
        action: "Allow"; glyph: "bot"
        onAnswered: ok => { visible = false; root.closed(); if (ok) root.claude.set(root.path, true) }
    }
}

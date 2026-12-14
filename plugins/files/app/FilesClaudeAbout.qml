import QtQuick
import qs
import qs.kit
import "Format.js" as Format

// Over Claude's field in Files (#5154): what goes with the next message, the open folder, what is selected and the
// file in Quick Look, so nothing is sent unseen. What is outside the folders Claude can use, and what it never reads
// (hidden, keys, passwords), is said too, as `files chat about` finds it by the tools' own rules (chat_guard.py):
// selected there, a file goes as an attachment would, read and never changed.
Column {
    id: root
    required property QtObject c
    property var command: []
    property bool shown: false
    property string folder: ""
    property var selected: []
    property string looked: ""
    property string picked: ""              // the cursor's row: named, not attached
    property string home: ""
    property var found: ({ outside: 0, never: [], folder_outside: false })
    spacing: 3
    bottomPadding: 8
    visible: folder !== ""

    function tilde(p) { return p === home ? "~" : p.startsWith(home + "/") ? "~" + p.slice(home.length) : p }
    readonly property string line: {
        if (!folder) return ""
        const parts = [tilde(folder)]
        if (selected.length === 1) parts.push(Format.base(selected[0]))
        else if (picked) parts.push(Format.base(picked))
        if (selected.length > 1) parts.push(selected.length + " selected" + (selected.length > 50 ? " (the first 50 go)" : ""))
        if (looked && selected.indexOf(looked) < 0 && looked !== picked) parts.push("Quick Look: " + Format.base(looked))
        return "With your message: " + parts.join(" · ")
    }

    // Asked again a moment after the selection settles: a run of j presses asks once
    AppCli { id: cli; command: root.command }
    Timer { id: later; interval: 300; onTriggered: root.read() }
    onSelectedChanged: if (shown) later.restart()
    onFolderChanged: if (shown) later.restart()
    onLookedChanged: if (shown) later.restart()
    onShownChanged: if (shown) read()
    function read() {
        if (!folder) return
        cli.run(["chat", "about"], d => { if (d) found = d },
                JSON.stringify({ folder: folder, selected: selected.slice(0, 50), look: looked }))
    }

    Text {
        width: parent.width
        textFormat: Text.PlainText
        elide: Text.ElideMiddle
        text: root.line
        color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    Text {
        width: parent.width
        visible: root.found.outside > 0 || root.found.folder_outside
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: "Outside the folders Claude can use: it reads only what you selected here, nothing beside it, and changes "
              + "nothing there."
        color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
    Text {
        width: parent.width
        visible: root.found.never.length > 0
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        text: "Never read: " + root.found.never.join(", ") + " (hidden, or a key or a password)"
        color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.caption
    }
}

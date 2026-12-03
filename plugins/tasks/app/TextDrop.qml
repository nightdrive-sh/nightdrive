import QtQuick
import qs

// Text dragged into Tasks makes a task of it (#4274): a thread or message from Mail's list comes as its line (Mail's
// refs.js, #3611), which Claude reads the mail by, so the task's run finds it:
//     Mail: "Lunch on Friday" – Maija Meikäläinen, 25.11.2026 (thread:0000000000001a2b, read it with mail_thread)
// and words from any other app the same way. It opens New task with the text's first line as the title, to change or
// add to before ⏎, and the other lines (more threads, the rest of a paragraph) as its note. Let go over a project in
// the sidebar it goes there (its row lit, as for a task moved there: TaskDrag); elsewhere in the project that n would
// use (the open task's, the one on show, else asked: JumpMenu.newTask). With New task already open the text goes into
// its field; over the project manager's pane (PmPane, #4290) it goes into the manager's message instead, at its
// cursor, to ask it about or hand it the mail as work. Files (text/uri-list) are the page's to attach (TaskPage), and a task's Claude field takes text itself.
// The drop place lies under the page, so that page's own drop places come first; its frame lies over everything, put
// in the window's key root by the shell (frameParent).
Item {
    id: root
    required property QtObject c
    required property var app            // shell.qml: overlaid, openTask, view
    required property var sidebar        // Sidebar: dropAt, dropIndex, sources
    required property var jump           // JumpMenu: newTask, here
    required property var askNew         // NewTaskPrompt: shown, insert
    required property var ownDrag        // TaskDrag: a task of this window dragged out and back isn't new text
    required property var pm             // PmPane: visible, insertText
    property Item frameParent: null
    anchors.fill: parent

    property string target: ""           // the frame's words: where the task would go

    // The lines of the text, trimmed, the empty ones left out
    function lines(text) {
        return String(text || "").split(/\r?\n/).map(l => l.trim()).filter(l => l.length)
    }
    // {title, note}: the first line the title; the others the note, each a list item when they are all such lines
    // (several threads from Mail, tasks dragged from another window), else as they came
    function split(text) {
        const all = lines(text)
        const rest = all.slice(1)
        const refs = rest.length && rest.every(l => /^(Mail|Task #\d+): /.test(l))
        return { title: all[0] || "", note: refs ? rest.map(l => "- " + l).join("\n") : rest.join("\n") }
    }

    function takes(d) {
        return d.hasText && !d.hasUrls && !ownDrag.active && (!app.overlaid || askNew.shown) && lines(d.text).length > 0
    }
    // The project under the pointer in the sidebar, if any
    function overProject(d) {
        const p = drop.mapToItem(null, d.x, d.y)
        return sidebar.dropAt(p, i => sidebar.sources[i].kind === "list")
    }
    // Over the project manager's pane, while it shows
    function overPm(d) {
        if (!pm.visible) return false
        const p = drop.mapToItem(pm, d.x, d.y)
        return p.x >= 0 && p.y >= 0 && p.x < pm.width && p.y < pm.height
    }
    function place(d) {
        if (askNew.shown) { sidebar.dropIndex = -1; target = "Drop into New task"; return }
        if (overPm(d)) { sidebar.dropIndex = -1; target = "Drop into the Project Manager's message"; return }
        const i = overProject(d)
        sidebar.dropIndex = i
        const here = i >= 0 ? sidebar.sources[i] : jump.here()
        target = here ? "Drop for a new task in " + here.name : "Drop for a new task"
    }

    // The text as it would arrive, for a test without a drag (TasksIpc dropText): index, a sidebar row, or -1; toPm,
    // let go over the project manager's pane
    function make(text, index, toPm) {
        const t = split(text)
        if (!t.title) return
        if (askNew.shown) { askNew.insert(text); return }
        if (toPm && pm.visible) { pm.insertText(text.trim()); return }
        const draft = { id: "", title: t.title, note: t.note, pictures: [] }
        const s = index >= 0 ? sidebar.sources[index] : null
        if (s && s.kind === "list") jump.edits.add("", s.id, s.name, draft)
        else jump.newTask("", draft)
    }

    DropArea {
        id: drop
        anchors.fill: parent
        onEntered: d => {
            if (!root.takes(d)) { d.accepted = false; return }
            root.place(d)
        }
        onPositionChanged: d => root.place(d)
        onExited: root.sidebar.dropIndex = -1
        onDropped: d => {
            const i = root.sidebar.dropIndex
            root.sidebar.dropIndex = -1
            if (!root.takes(d)) return
            d.acceptProposedAction()
            root.make(d.text, i, root.overPm(d))
        }
    }

    Rectangle {
        parent: root.frameParent || root
        z: 99
        visible: drop.containsDrag
        // Beside the sidebar, whose project rows light up themselves; the sidebar alone (narrow): over it
        x: root.sidebar.visible && !root.sidebar.alone ? root.sidebar.width + 8 : 8
        y: 8
        width: (parent ? parent.width : 0) - x - 8
        height: (parent ? parent.height : 0) - 16
        radius: 12
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.08)
        border.color: root.c.primary; border.width: 2
        Text {
            anchors.centerIn: parent
            width: parent.width - 48
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: root.target
            font.family: root.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.medium
            color: root.c.primary
        }
    }
}

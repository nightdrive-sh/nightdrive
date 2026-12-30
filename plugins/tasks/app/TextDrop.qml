import QtQuick
import qs
import "FileUrl.js" as FileUrl

// What is dragged into Tasks from elsewhere, by where it is let go (#4274, #4290):
// - on a project in the sidebar (its row lit, as for a task moved there: TaskDrag): New task in that project;
// - on the task list (framed): New task in the project on show, or the one n would use (JumpMenu.newTask);
// - on the project manager's pane (framed): into its message at the cursor, to ask it about or hand over as work;
// - with New task open (its card framed): into its field;
// - in a narrow window, where the manager takes turns with the list: on its place at the list's foot (PmDropPlace,
//   #6349), into its message. Held there the manager comes to the list's place; a drag that leaves puts the list back.
// Elsewhere it isn't taken. What comes:
// - text: a thread or message from Mail's list comes as its line (Mail's refs.js, #3611), which Claude reads the mail
//       Mail: "Lunch on Friday" – Maija Meikäläinen, 25.11.2026 (thread:0000000000001a2b, read it with mail_thread)
//   by, so the task's run finds it; a task from another Tasks window as its line; words from any app. The first line
//   is New task's title (to change or add to before ⏎), the others its note;
// - a link from a browser (http(s) in text/uri-list, often with no text): its address, as text;
// - files (file:// URLs): New task with them under its field, attached once it is added (an empty title for the
//   user's words); the PM's message takes them as a paste.
// The drop place lies under the task page, whose own places (files, its Claude field) come first, and over the list
// and the PM pane; its frame lies over everything, put in the window's key root by the shell (frameParent).
Item {
    id: root
    required property QtObject c
    required property var app            // shell.qml: overlaid
    required property var sidebar        // Sidebar: dropAt, dropIndex, sources
    required property var jump           // JumpMenu: newTask, here, edits
    required property var askNew         // NewTaskPrompt: shown, card, insert, dropFiles
    required property var ownDrag        // TaskDrag: a task of this window dragged out and back isn't new
    required property var pm             // PmPane: visible, insertText, takeFiles
    required property Item list          // TaskList: visible, the place for a task in the project on show
    property Item frameParent: null
    anchors.fill: parent

    property string region: ""           // where a drop would go now: new, pm, pmplace, project, list; "": nowhere
    property string target: ""           // the frame's words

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
    // {text, paths}: files when any came (a file manager sends their paths as text too), else the text, else links
    function payload(d) {
        const paths = FileUrl.paths(FileUrl.dropped(d))
        return paths.length ? { text: "", paths: paths } : { text: FileUrl.words(d), paths: [] }
    }
    function takes(d) {
        if (ownDrag.active || app.overlaid && !askNew.shown) return false
        const p = payload(d)
        return p.paths.length > 0 || lines(p.text).length > 0
    }

    function inside(item, d) {
        if (!item || !item.visible) return false
        const p = drop.mapToItem(item, d.x, d.y)
        return p.x >= 0 && p.y >= 0 && p.x < item.width && p.y < item.height
    }
    // The region under the pointer, and the sidebar's row lit for a project
    function place(d) {
        let i = -1
        spot = Qt.point(d.x, d.y)
        if (askNew.shown) region = "new"
        else if (pmPlace.over(drop, d)) region = "pmplace"
        // In the list's place it takes its margins too: under them is only the list it hides
        else if (inside(pm, d) || pm.visible && !app.pmWide && inside(list, d) && drop.mapToItem(pm, d.x, d.y).y >= 0) region = "pm"
        else if ((i = sidebar.dropAt(drop.mapToItem(null, d.x, d.y), k => sidebar.sources[k].kind === "list")) >= 0)
            region = "project"
        else if (inside(list, d)) region = "list"
        else region = ""
        sidebar.dropIndex = i
        const here = region === "project" ? sidebar.sources[i] : jump.here()
        target = region === "new" ? "Drop into New task"
               : region === "pm" || region === "pmplace" ? "Drop into the Project Manager's message"
               : here ? "Drop for a new task in " + here.name : "Drop for a new task"
        // Elsewhere the drag says it can't be let go here
        d.accepted = region !== ""
    }
    function clear() { region = ""; sidebar.dropIndex = -1; posed = false }
    // Gone without a drop: the list back, when the drag had turned it to the manager
    function leave() { clear(); if (app.pmPeek) app.endPeek(false) }
    readonly property bool held: drop.containsDrag || posed
    property point spot: Qt.point(0, 0)     // where it is held, asked again once the manager has come under it
    // A drag held at x, y of the window, without one (TasksIpc dragOver): the frame and the lit row as for a real
    // one, for tests and screenshots; x < 0 ends it
    property bool posed: false
    function pose(x, y) {
        if (x < 0) { leave(); return }
        const p = drop.mapFromItem(null, x, y)
        place({ x: p.x, y: p.y, accepted: true })
        posed = true
    }

    // What came, let go in a region (and a sidebar row's index for project); also for a test without a drag
    // (TasksIpc dropText, dropFiles)
    function make(text, paths, where, index) {
        paths = paths || []
        const t = split(text)
        if (!t.title && !paths.length) return
        if (askNew.shown) { if (paths.length) askNew.dropFiles(paths); else askNew.insert(text); return }
        if (where === "pm" || where === "pmplace") {
            if (where === "pmplace") app.peekPm()
            if (!pm.visible) return
            app.endPeek(true)
            if (paths.length) pm.takeFiles(paths)
            else pm.insertText(String(text).trim())
            return
        }
        const draft = { id: "", title: t.title, note: t.note, pictures: paths }
        const s = where === "project" && index >= 0 ? sidebar.sources[index] : null
        if (s && s.kind === "list") jump.edits.add("", s.id, s.name, draft)
        else if (where === "list") jump.newTask("", draft)
    }

    DropArea {
        id: drop
        anchors.fill: parent
        onEntered: d => {
            if (!root.takes(d)) { d.accepted = false; return }
            root.place(d)
            // Refused here, it isn't asked again as it moves on to a place that takes it. Over a task's page there is
            // none for it to come to (the page's own drops refused it), so there it is refused
            d.accepted = root.region !== "" || !root.app.openTask
        }
        onPositionChanged: d => root.place(d)
        onExited: root.leave()
        onDropped: d => {
            const where = root.region, i = root.sidebar.dropIndex
            root.clear()
            if (where && root.takes(d)) {
                d.acceptProposedAction()
                const p = root.payload(d)
                root.make(p.text, p.paths, where, i)
            }
            root.leave()                // let go elsewhere than on the manager: nothing left turned
        }
    }

    PmDropPlace {
        id: pmPlace
        c: root.c
        shown: root.held && !root.askNew.shown && root.app.pmAway
        lit: root.region === "pmplace"
        parent: root.frameParent || root
        z: 98
        x: root.list.x + 16; width: root.list.width - 32
        y: root.list.y + root.list.height - height - 16
        // It comes with the drag, whose first event was before it: one that begins on it and holds still is on it too
        onShownChanged: if (shown && root.region === "list") root.place({ x: root.spot.x, y: root.spot.y, accepted: true })
        onStayed: {
            root.app.peekPm()
            root.place({ x: root.spot.x, y: root.spot.y, accepted: true })
        }
    }

    // The frame around the place it would go (a project's row in the sidebar lights itself instead), its words in a
    // pill at its foot, so the rest of the window stays as it was
    Rectangle {
        id: frame
        readonly property Item on: root.region === "new" ? root.askNew.card
                                 : root.region === "pm" ? root.pm
                                 : root.region === "list" ? root.list : null
        // The list has no box of its own: the frame keeps clear of its edges; the PM's and New task's are their own
        readonly property int inset: root.region === "list" ? 8 : 0
        readonly property rect at: on && parent ? on.mapToItem(parent, 0, 0, on.width, on.height) : Qt.rect(0, 0, 0, 0)
        parent: root.frameParent || root
        z: 99
        visible: root.held && on !== null
        x: at.x + inset; y: at.y + inset
        width: at.width - 2 * inset; height: at.height - 2 * inset - (pmPlace.shown ? pmPlace.height + 16 : 0)
        radius: root.region === "new" ? 16 : root.region === "pm" ? 14 : 12
        color: root.region === "list" ? Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.06) : "transparent"
        border.color: root.c.primary; border.width: 2
        Rectangle {
            visible: root.region !== "new"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom; anchors.bottomMargin: root.region === "pm" ? 84 : 24
            width: Math.min(words.implicitWidth + 32, parent.width - 24)
            height: words.implicitHeight + 16
            radius: height / 2
            color: root.c.primary
            Text {
                id: words
                anchors.centerIn: parent
                width: parent.width - 32
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: root.target
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                color: root.c.solid
            }
        }
    }
}

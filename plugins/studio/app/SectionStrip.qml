import QtQuick
import qs
import qs.kit
import "sections.js" as Sections
import "TrackColors.js" as TrackColors

// The song's sections (#5329, sections.js) as named blocks over the timeline's bar numbers, each name its own colour.
// A click picks one: its notes on the picked track selected, the marker at its start. Dragging one moves what is in it
// on every track to another place between sections (the others close up and make room), ⌥ dragging puts a copy there;
// its edges stretch it (past the next one, room is made). A double click renames it; a right click gives its menu
// (Loop, Rename, Duplicate, Add Section After, Delete); on the empty strip a double click or Add Section adds one. Every change is one undo step
// (Song.arrange). It follows the roll or the audio lane below it: their scale (ppb), scroll (viewX) and left column.
Item {
    id: strip
    required property QtObject c
    required property QtObject song
    property Item view: null                // the roll or the lane: ppb, viewX
    property int leftW: 56                  // their key column's or meter's width, which the strip leaves empty
    signal picked(real start, real end)    // a click on a section: its notes selected, the marker there (Studio)
    signal told(string text)                // a word for the window's message line
    signal loopSet(real start, real end)
    signal arranged()                       // the song changed by the strip: what points into it by index lets go
    signal finished()                       // a name typed or let go: the keys back to the window
    objectName: "sectionStrip"
    clip: true

    readonly property var project: song.project
    readonly property var sections: Sections.list(project)
    readonly property real ppb: view ? view.ppb : 8
    readonly property real viewX: view ? view.viewX : 0
    readonly property int looped: project ? Sections.looped(project) : -1
    readonly property int edgeW: 6

    // A drag under way: what it does (move, copy, left, right), the section, and the sections as it would leave them
    property string mode: ""
    property int dragged: -1
    property real target: 0                 // move: the new start; copy: where the copy goes; left, right: the edge
    property var preview: null
    readonly property var shown: preview ? Sections.list(preview) : sections
    // Which of `shown` is the one dragged (its copy, while copying), drawn brighter
    // (a stretch keeps the order; a move or copy starts at the target)
    readonly property int lit: dragged < 0 || !preview ? -1
        : mode === "left" || mode === "right" ? dragged
        : shown.findIndex(s => Math.abs(s.start - target) < 1e-6)
    property int editing: -1                // the section whose name is being typed
    // The song replaced under a drag or a name being typed (undo, redo, another song): their index and place were the
    // old song's, and would act on another section of this one
    Connections {
        target: strip.song
        function onEraChanged() { strip.cancel(); if (strip.editing >= 0) { strip.editing = -1; strip.finished() } }
    }
    function commit(p) { if (p) { song.arrange(p); arranged() } }
    function rename(i, text) { editing = -1; commit(Sections.rename(project, i, text)); finished() }

    function colorOf(name) { return TrackColors.of(c.primary, Sections.hueOf(name) + 1) }
    function xOf(beat) { return leftW + beat * ppb - viewX }
    function beatAt(x) { return (x - leftW + viewX) / ppb }

    // The section at x and whether at its edge: { i, edge: "left" | "right" | "" }
    function hit(x) {
        for (let i = 0; i < sections.length; i++) {
            const a = xOf(sections[i].start), b = xOf(Sections.end(sections[i]))
            if (x < a || x > b) continue
            if (x - a <= edgeW && b - a > 3 * edgeW) return { i: i, edge: "left" }
            if (b - x <= edgeW) return { i: i, edge: "right" }
            return { i: i, edge: "" }
        }
        return { i: -1, edge: "" }
    }

    // ---- What the mouse does, also called over IPC for checks and pictures (a test window gets no mouse)

    // The drag's place, from where it was taken (grab: beats into the section) to `beat`
    function dragTo(beat, copy) {
        const s = sections[dragged], p = project
        if (!s) return
        if (mode === "move" || mode === "copy") {
            mode = copy ? "copy" : "move"
            const want = beat - grab
            target = copy ? Sections.nearestCopy(p, dragged, want) : Sections.nearest(p, dragged, want)
            preview = (copy ? Sections.duplicate(Sections.bare(p), dragged, target)
                            : Sections.move(Sections.bare(p), dragged, target)) || Sections.bare(p)
        } else {
            target = beat
            const r = mode === "left" ? Sections.stretch(Sections.bare(p), dragged, beat, Sections.end(s))
                                      : Sections.stretch(Sections.bare(p), dragged, s.start, beat)
            preview = r || Sections.bare(p)
        }
    }
    property real grab: 0
    function begin(i, how, beat) {
        dragged = i
        mode = how
        grab = beat - sections[i].start
        preview = null
    }
    function finish() {
        const s = sections[dragged], p = project
        let next = null
        if (s && preview) {
            if (mode === "move") next = Sections.move(p, dragged, target)
            else if (mode === "copy") next = Sections.duplicate(p, dragged, target)
            else if (mode === "left") next = Sections.stretch(p, dragged, target, Sections.end(s))
            else if (mode === "right") next = Sections.stretch(p, dragged, s.start, target)
        }
        const where = mode === "copy" ? target : next && mode === "move" ? target : -1
        mode = ""; dragged = -1; preview = null
        commit(next)
        if (where >= 0) {
            const n = Sections.list(song.project).find(x => Math.abs(x.start - where) < 1e-6)
            if (n) picked(n.start, Sections.end(n))
        }
    }
    // A double click at x (the strip's): on a section its name typed, on the empty strip a section there (as the menu's
    // Add Section)
    function doubleClickAt(x) {
        const h = hit(x)
        if (h.i < 0) add(beatAt(x))
        else if (h.edge === "") editing = h.i
    }
    function cancel() { mode = ""; dragged = -1; preview = null }
    function pick(i) { const s = sections[i]; if (s) picked(s.start, Sections.end(s)) }
    // For checks: section i dragged to beat (its start there), a copy with copy; let go when done
    function testDrag(i, beat, copy, done) {
        if (!sections[i]) return false
        begin(i, "move", sections[i].start)
        dragTo(beat, copy)
        if (done) finish()
        return true
    }
    function testStretch(i, edge, beat, done) {
        if (!sections[i]) return false
        begin(i, edge, beat)
        dragTo(beat, false)
        if (done) finish()
        return true
    }

    function loop(i) {
        const s = sections[i]
        if (!s) return
        if (looped === i) loopSet(0, 0)
        else loopSet(s.start, Sections.end(s))
    }
    // L: the section the marker is in loops (again: no loop)
    function loopAt(beat) {
        const i = Sections.at(sections, beat)
        if (i < 0) { told("The marker isn't in a section"); return }
        loop(i)
    }
    function add(beat) {
        const p = Sections.add(project, beat)
        if (!p) { told("No room for a section there"); return }
        commit(p)
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.28) }
    Text {
        width: strip.leftW - 8; x: 8
        anchors.verticalCenter: parent.verticalCenter
        text: "Sections"
        elide: Text.ElideRight
        font.family: strip.c.font; font.pixelSize: 10
        color: strip.c.faint
    }
    // A song without sections (one from before them): what the strip is for
    Text {
        visible: strip.sections.length === 0
        x: strip.leftW + 8
        anchors.verticalCenter: parent.verticalCenter
        text: "Double-click or right click to add a section: Intro, Verse, Chorus…"
        font.family: strip.c.font; font.pixelSize: 10
        color: strip.c.faint
    }

    Repeater {
        model: strip.shown
        delegate: Rectangle {
            id: block
            required property var modelData
            required property int index
            readonly property color tint: strip.colorOf(modelData.name)
            readonly property bool hot: index === strip.lit
            x: strip.xOf(modelData.start) + 1
            y: 2
            width: Math.max(2, modelData.len * strip.ppb - 2)
            height: strip.height - 4
            radius: 4
            color: Qt.rgba(tint.r, tint.g, tint.b, hot ? 0.55 : 0.3)
            border.width: 1
            border.color: hot ? strip.c.title : Qt.rgba(tint.r, tint.g, tint.b, 0.8)
            Rectangle { x: 1; y: 3; width: 3; height: parent.height - 6; radius: 1.5; color: block.tint }
            Row {
                x: 8; anchors.verticalCenter: parent.verticalCenter
                width: parent.width - 12
                spacing: 4
                clip: true
                Text {
                    visible: !strip.preview && block.index === strip.looped
                    text: Icons.g("repeat")
                    font.family: Icons.family; font.pixelSize: 11
                    color: strip.c.accent
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    visible: strip.editing !== block.index || strip.preview !== null
                    text: block.modelData.name
                    font.family: strip.c.font; font.pixelSize: 11; font.weight: Theme.weight.medium
                    color: strip.c.title
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            TextInput {
                visible: strip.editing === block.index && strip.preview === null
                x: 8; width: parent.width - 12
                anchors.verticalCenter: parent.verticalCenter
                text: block.modelData.name
                font.family: strip.c.font; font.pixelSize: 11; font.weight: Theme.weight.medium
                color: strip.c.title
                clip: true
                selectionColor: strip.c.textSel; selectedTextColor: strip.c.textSelText
                onVisibleChanged: if (visible) { forceActiveFocus(); selectAll() }
                // ⏎ taken here, not through onAccepted, as in TrackList: it went on to the window's keys too. Accepted
                // first: the rename may build this field anew
                Keys.onPressed: e => {
                    if (e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter) return
                    e.accepted = true
                    strip.rename(block.index, text)
                }
                Keys.onEscapePressed: { strip.editing = -1; strip.finished() }
                onActiveFocusChanged: if (!activeFocus && strip.editing === block.index) strip.editing = -1
            }
        }
    }
    // Where a copy goes, while ⌥ dragging
    Rectangle {
        visible: strip.mode === "copy" && strip.preview !== null
        x: strip.xOf(strip.target) - 1
        width: 2; height: strip.height
        color: strip.c.accent
    }

    MouseArea {
        anchors.fill: parent
        anchors.leftMargin: strip.leftW
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        hoverEnabled: true
        property real pressX: 0
        property var at: ({ i: -1, edge: "" })
        readonly property var over: containsMouse ? strip.hit(mouseX + strip.leftW) : ({ i: -1, edge: "" })
        cursorShape: strip.mode === "copy" ? Qt.DragCopyCursor
                   : strip.mode === "move" ? Qt.ClosedHandCursor
                   : strip.mode !== "" || over.edge !== "" ? Qt.SizeHorCursor
                   : over.i >= 0 ? Qt.OpenHandCursor : Qt.ArrowCursor
        onPressed: m => {
            const x = m.x + strip.leftW
            at = strip.hit(x)
            pressX = m.x
            if (m.button === Qt.RightButton) { strip.openMenu(at.i, strip.beatAt(x), m.x + strip.leftW, m.y); return }
            if (at.i >= 0) strip.begin(at.i, at.edge || "move", strip.beatAt(x))
        }
        onPositionChanged: m => {
            if (!pressed || strip.dragged < 0) return
            if (strip.preview === null && Math.abs(m.x - pressX) < 4) return
            strip.dragTo(strip.beatAt(m.x + strip.leftW), (m.modifiers & Qt.AltModifier) !== 0)
        }
        property bool twice: false          // this press was a double click's second: its release is no click
        onReleased: m => {
            if (twice) { twice = false; return }
            if (m.button !== Qt.LeftButton || strip.dragged < 0) return
            if (strip.preview !== null) { strip.finish(); return }
            const i = strip.dragged
            strip.cancel()
            strip.pick(i)
        }
        // Its release would pick the section as a click, and the keys going back to the window would close the name
        // field it opens
        onDoubleClicked: m => {
            if (m.button !== Qt.LeftButton) return
            twice = true
            strip.cancel()
            strip.doubleClickAt(m.x + strip.leftW)
        }
        onCanceled: strip.cancel()
    }

    // ---- The menu: as every app's (kit/README.md › menus), what is done most first, what takes it away last

    property int menuSection: -1
    property real menuBeat: 0
    function openMenu(i, beat, x, y) {
        menuSection = i
        menuBeat = beat
        spot.x = x - 24
        spot.y = y
        if (i < 0) {
            menu.open(spot, [{ id: "add", text: "Add Section", glyph: "plus" }])
            return
        }
        menu.open(spot, [
            { id: "loop", text: looped === i ? "Stop Looping" : "Loop", glyph: "repeat", keys: "L" },
            { id: "rename", text: "Rename", glyph: "pencil" },
            { id: "duplicate", text: "Duplicate", glyph: "copy" },
            { id: "after", text: "Add Section After", glyph: "list-plus" },
            { id: "delete", text: "Delete Section", glyph: "trash-2", line: true }
        ])
    }
    // For checks and pictures: section n's menu (-1: the empty strip's at beat)
    function testMenu(n, beat) {
        const s = sections[n]
        openMenu(n, s ? s.start : beat, s ? xOf(s.start) + 30 : xOf(beat), strip.height / 2)
        return true
    }
    function act(id) {
        const i = menuSection, s = sections[i]
        if (id === "add") add(menuBeat)
        else if (id === "loop") loop(i)
        else if (id === "rename") editing = i
        else if (id === "duplicate" && s) commit(Sections.duplicate(project, i, Sections.end(s)))
        else if (id === "after") commit(Sections.insertAfter(project, i))
        else if (id === "delete") commit(Sections.remove(project, i))
    }

    Item { id: spot; width: 1; height: 0 }

    AppMenu {
        id: menu
        c: strip.c
        search: false
        menuWidth: 240
        onPicked: item => strip.act(item.id)
    }
}

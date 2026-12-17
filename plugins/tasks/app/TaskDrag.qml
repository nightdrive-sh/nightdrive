import QtQuick
import QtQuick.Effects
import qs
import qs.kit

// A task dragged out of Tasks (Jari, #3881), as Mail's threads go (plugins/mail/app/OutDrag.qml, #3611): text/plain, a
// line saying what it is and how Claude reads it, for a Claude Code terminal; any app that takes text gets the same:
//     Task #3881: "Keyboard highlight" (Nightdrive; read it with tasks_get)
// It starts once the pointer leaves the window (TaskLine), as inside it a drag reorders a project's tasks, or moves the
// task to another project dropped on in the sidebar (over, drop: Sidebar's dropIndex shows where, as Mail's folders).
// The drag runs from this item, which lives as long as the window, not from the row: Qt makes the drag's mime data a
// child of the item that started it and runs a nested loop until the drop, so a row recycled meanwhile took the data
// with it and the drop read freed memory (OutDrag.qml, the desktop's DragOut.qml, #3020). grabToImage takes a frame,
// too late once the drag runs, so prepare() makes the chip's picture as the drag may begin.
Item {
    id: root
    required property QtObject c
    property var grab: null                // the chip's picture: kept alive, its url is the drag's image
    property var chain: []
    readonly property bool active: src.Drag.active
    property var sidebar: null             // Sidebar: its projects take a dragged task
    property var marks: null               // Marks: a marked task dragged takes the other marked ones along (#4857)
    property var mover: null               // CutTasks: moveInto, as p's paste

    property bool held: false              // a row is dragged inside the window: the reads wait (Reads.held, #4766)
    property var target: null              // the project under it, itself: its row's place may change before the drop

    // The tasks a drag of t moves: the marked ones, in the list's order, when t is one of them; else t alone (#4857)
    function group(t) { return marks && marks.has(t) && marks.count > 1 ? marks.tasks : [t] }

    // Inside the window: the project under the pointer, if one of the dragged tasks isn't in it already
    function over(scenePos, t) {
        at = scenePos
        inside = true
        held = true
        if (!sidebar) return
        sidebar.dropIndex = sidebar.dropAt(scenePos, i => {
            const s = sidebar.sources[i]
            return s.kind === "list" && group(t).some(x => x.list_id !== s.id)
        })
        target = sidebar.sources[sidebar.dropIndex] || null
    }
    // On release: moved to the project under it, true; else false (the reorder's drop goes on)
    function drop(t) {
        const s = target
        leave()
        if (!s) return false
        mover.moveInto(group(t), null, s.id, s.name)
        return true
    }
    // The button is up (shell.qml) and the row never said so: the list scrolled it away under the drag. Else the reads
    // would wait for its drop for good
    function lost(mover) { if (held) { mover.cancel(); leave() } }
    // Out of the window, or the rows replaced under it (TaskList): it drops on nothing
    function leave() { inside = false; held = false; target = null; if (sidebar) sidebar.dropIndex = -1 }

    // The title is words that go into the user's prompt: one line, no control or direction characters, its double
    // quotes made single so the quoted title ends where it seems to, cut short (as Mail's refs.js does a subject)
    readonly property int most: 80
    function clean(s) {
        const hidden = new RegExp("[\\u0000-\\u001f\\u007f-\\u009f\\u200b-\\u200f\\u2028-\\u202e\\u2060-\\u206f\\ufeff]+", "g")
        const t = String(s || "").replace(hidden, " ").replace(/\s+/g, " ").trim().replace(/"/g, "'")
        const chars = Array.from(t)
        return chars.length > most ? chars.slice(0, most - 1).join("").replace(/\s+$/, "") + "…" : t
    }
    // Ends in a space, for the words typed after it
    function line(t) { return "Task #" + t.number + ": \"" + clean(t.title) + "\" (" + clean(t.list) + "; read it with tasks_get) " }

    function prepare(t) {
        held = true
        const ts = group(t)
        chip.label = ts.length > 1 ? ts.length + " tasks" : "#" + t.number + "  " + (t.title || "")
        chip.grabToImage(r => root.grab = r, Qt.size(chip.width, chip.height))
    }
    function start(item, t) {
        if (src.Drag.active || !t) return
        const c = []
        for (let o = item; o; o = o.parent) c.push(o)
        chain = c
        src.Drag.mimeData = { "text/plain": group(t).map(line).join("\n") }
        src.Drag.imageSource = grab ? grab.url : ""
        src.Drag.hotSpot = Qt.point(chip.room - 12, chip.height / 2)     // the chip just right of the pointer
        src.Drag.active = true
    }
    // Cancels a drag Qt hasn't started yet; one that runs goes on until the drop
    function release(item) { if (chain.indexOf(item) >= 0) src.Drag.active = false }

    // The chip: what follows the pointer, inside the window (ghost) and out of it (chip's picture). No edge, a soft
    // shadow under it as the kit's menus have (Jari, #3881); room around the card for the shadow, in the picture too
    component Chip: Item {
        id: box
        property string label: ""
        readonly property int room: 24
        width: card.width + 2 * room; height: card.height + 2 * room
        RectangularShadow {
            anchors.fill: card
            radius: card.radius
            blur: 20
            offset.y: 6
            color: Qt.rgba(0, 0, 0, 0.6)
        }
        Rectangle {
            id: card
            x: box.room; y: box.room
            width: Math.min(320, 12 + 18 + 10 + name.implicitWidth + 14); height: 34
            radius: 8
            color: root.c.solid
            Text {
                x: 12; width: 18
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("list-checks"); font.family: Icons.family; font.pixelSize: 15
                color: root.c.primary
            }
            Text {
                id: name
                x: 40; width: card.width - 40 - 14
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: box.label; font.family: root.c.font; font.pixelSize: Theme.size.small
                color: root.c.title
            }
        }
    }
    // Drawn out of sight, for grabToImage; its width from the label's implicitWidth (a Row lays out a frame later)
    Chip { id: chip; x: -2000; y: 0 }
    // Inside the window the chip follows the pointer, as it does once the drag is out (Jari, #3881): moved up to the
    // window's content item, so it draws over the sidebar and the list alike
    readonly property Item windowItem: Window.window ? Window.window.contentItem : null
    property point at
    property bool inside: false
    Chip {
        parent: root.inside && root.windowItem ? root.windowItem : root
        visible: root.inside
        label: chip.label
        x: root.at.x + 12 - room; y: root.at.y - height / 2     // just right of the pointer, as the drag's hotSpot
        z: 1000
        opacity: 0.95
    }

    Item {
        id: src
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction
        Drag.onActiveChanged: if (!Drag.active) root.chain = []
    }
}

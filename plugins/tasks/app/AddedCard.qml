import QtQuick
import qs
import qs.kit
import "Kinds.js" as Kinds

// The tasks a run or a project manager added, a card in its thread in place of a notification each (#4481,
// lib/added_card.py): those added in a row are one card. Drawn by the kit's ClaudeItemCard (#5470), as what any app's
// Claude adds (Forge's prints), so a task looks the same as they do: its type's glyph, its title, and "#N · list ·
// due" under it. It stands in for another session's message (Thread.qml: from.kind "added").
// One task: a click opens it; Do task (while it is open with no session yet: a running one's Do task would stop it)
// and Undo. Several: "15 tasks added", their numbers under it, and Undo, which takes them all back; folded to that
// card, as many runs report in a thread, a click opens the list, a row each, a click opening its task and Do task at
// its end under the pointer. A task no longer there (undone, thrown away) or done is struck through (#4985), and Undo
// goes once none is left. One added after the window last read its tasks isn't in them yet: it counts as there, by its
// line's title, until a read begun since has come (tasksAt; the thread is often read first, and it showed struck, #5913).
Item {
    id: card
    required property var c
    property var from: ({})            // {kind: "added", tasks: [{id, number, title, undo, at}]}: at in seconds
    property string text: ""           // its words ("15 tasks added: #4466–#4480"), unused here
    property var linkMenu: null
    property var tasks: []             // the window's tasks: which are still there, done, or have a session
    property double tasksAt: 0         // when the read they came with began, ms
    property var keep: null            // Thread.qml's fromOpen: the view makes a row again, which would fold it back
    signal openNumber(int n)
    signal doNumber(int n)
    signal undo(var sids)

    readonly property var added: from.tasks || []
    readonly property bool many: added.length > 1
    function live(n) { return tasks.find(t => t.number === n) || null }
    function unread(n) { const a = added.find(x => x.number === n); return !!a && a.at * 1000 > tasksAt }
    function canDo(n) { const t = live(n); return !!t && !t.done && !t.session }
    // Newest first, as each was a change of its own: those still there
    readonly property var sids: added.filter(a => a.undo && (live(a.number) || unread(a.number))).map(a => a.undo).reverse()

    readonly property string key: "added|" + (added.length ? added[0].id : "")
    property bool ownOpen: false
    readonly property bool open: many && (keep ? !!keep.fromOpen[key] : ownOpen)
    function toggle() { if (!many) return; if (keep) keep.toggleFrom(key); else ownOpen = !ownOpen }

    // "#4466–#4480" for a run of numbers, else them all (added.numbers)
    readonly property string range: {
        const ns = added.map(a => a.number).filter(n => n > 0).sort((a, b) => a - b)
        if (ns.length > 2 && ns[ns.length - 1] - ns[0] === ns.length - 1) return "#" + ns[0] + "–#" + ns[ns.length - 1]
        return ns.map(n => "#" + n).join(", ")
    }

    // A task as the kit's card shows it (ClaudeItemCard.itemLook): ref is "#N". Read from the window's tasks in the
    // binding, so the card follows a task done, started or undone; null once it is gone. Not read yet: its number alone,
    // the name from the line
    function taskLook(ref) {
        const n = parseInt(ref.slice(1)), t = live(n)
        if (!t) return unread(n) ? { facts: [ref] } : null
        const kind = Kinds.of(t.kind)
        return {
            name: t.title,
            facts: ["#" + t.number, t.list, t.done ? "Done" : t.session ? "" : t.due_label],
            glyph: t.done ? "circle-check" : kind ? kind.icon : "list-checks",
            struck: !!t.done
        }
    }
    function item(a) { return { ref: "#" + a.number, title: a.title || "" } }

    implicitHeight: many ? group.implicitHeight : one.implicitHeight
    width: parent ? parent.width : 460

    // One task: the card, Do task and Undo before its chevron, their labels dropped when they would cut its title
    // (their tips say the rest). Measured apart from the card, so the buttons' width doesn't loop back into it
    TextMetrics {
        id: titleWidth
        text: card.added.length ? card.added[0].title || "" : ""
        font.family: card.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
    }
    readonly property bool tight: titleWidth.width + 300 > one.width
    ClaudeItemCard {
        id: one
        visible: !card.many && card.added.length > 0
        c: card.c
        item: card.added.length ? card.item(card.added[0]) : { ref: "", title: "" }
        itemLook: ref => card.taskLook(ref)
        glyph: "list-checks"
        onOpened: ref => card.openNumber(parseInt(ref.slice(1)))
        trailing: [
            AppButton {
                visible: !card.many && card.added.length > 0 && card.canDo(card.added[0].number)
                compact: card.tight
                c: card.c; quiet: true
                glyph: "play"; label: "Do task"
                tip: "Start its run, without opening it"
                onClicked: card.doNumber(card.added[0].number)
            },
            AppButton {
                visible: !card.many && card.sids.length > 0
                compact: card.tight
                c: card.c; quiet: true
                glyph: "undo"; label: "Undo"
                tip: "Take the task back"
                onClicked: card.undo(card.sids)
            }
        ]
    }

    // Several: a card that folds, and once opened a compact card for each task under it
    Column {
        id: group
        visible: card.many
        width: parent.width
        spacing: 4
        ClaudeItemCard {
            id: head
            c: card.c
            item: ({ ref: "many", title: "" })
            itemLook: () => ({ name: card.added.length + " tasks added", facts: card.range, glyph: "list-checks" })
            mark: card.open ? "chevron-up" : "chevron-down"
            onOpened: card.toggle()
            trailing: [
                AppButton {
                    visible: card.many && card.sids.length > 0
                    c: card.c; quiet: true
                    glyph: "undo"; label: "Undo"
                    tip: "Take back the " + card.sids.length + " tasks still here"
                    onClicked: card.undo(card.sids)
                }
            ]
        }
        Repeater {
            model: card.open ? card.added : []
            ClaudeItemCard {
                id: row
                required property var modelData
                compact: true
                c: card.c
                item: card.item(modelData)
                itemLook: ref => card.taskLook(ref)
                glyph: "list-checks"
                onOpened: ref => card.openNumber(parseInt(ref.slice(1)))
                trailing: [
                    AppButton {
                        visible: row.hovered && card.canDo(row.modelData.number)
                        c: card.c; quiet: true
                        glyph: "play"; label: "Do task"
                        tip: "Start its run, without opening it"
                        onClicked: card.doNumber(row.modelData.number)
                    }
                ]
            }
        }
    }
}

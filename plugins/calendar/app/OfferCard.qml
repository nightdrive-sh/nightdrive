import QtQuick
import qs
import qs.kit

// One proposal of Claude's (#5132): each change on a row, what it does and when, as lib/chat_offer.py read it from the
// calendar (not as Claude tells it), with what it means beyond this calendar in the warning colour: the invited people
// hear of it, others see a shared calendar, a repeating event's change is this time or every time. A row's ✓ makes
// that one, ✕ drops it; the buttons under them make or drop all that wait. A click on a row shows its day.
Rectangle {
    id: root
    required property QtObject c
    required property var win
    required property var offer             // { id, items: [{ n, action, state, title, start, end, all_day, calendar_name, to, scope, repeat_text, invited, shared }] }
    property bool busy: false
    property int keyRow: -2                 // the keys' row (its index), the buttons' line (-1), or elsewhere (-2)
    property int keyAt: 0                   // the button on that line
    signal accept(var items)
    signal drop(var which)                  // a change's n, or "all"
    readonly property var open: offer.items.filter(i => i.state === "open")
    function press() {
        if (keyRow >= 0 && keyRow < open.length) accept([open[keyRow]])
        else buttons.press()
    }
    function dropKey() { if (keyRow >= 0 && keyRow < open.length) drop(open[keyRow].n) }

    // "Tue 15 Dec 13:00 – 15:00", "Fri 18 Dec, all day"
    function when(start, end, allDay) {
        const d = new Date(start.slice(0, 4), start.slice(5, 7) - 1, start.slice(8, 10))
        const day = Regional.dayName(d.getDay(), true) + " " + Regional.format(d, "day").replace(/^\S+,?\s+/, "")
        if (allDay) return day + (end && end !== start ? " – " + end.slice(8, 10) + "." + end.slice(5, 7) + "." : ", all day")
        return day + " " + Regional.time(start.slice(11, 16)) + " – " + Regional.time(end.slice(11, 16))
    }
    function line(i) {
        if (i.action === "move") {
            const to = i.to
            return when(i.start, i.end, i.all_day) + "  →  " + when(to.start, to.end, to.all_day)
                + (to.calendar !== i.calendar ? ", to " + to.calendar_name : "")
        }
        return when(i.start, i.end, i.all_day) + " · " + i.calendar_name
    }
    function notes(i) {
        const out = []
        if (i.repeat_text) out.push(i.scope === "all" ? "Every time (" + i.repeat_text.toLowerCase() + ")" : "Only this time of a repeating event")
        if (i.invited && i.action !== "add") out.push(i.invited + (i.invited === 1 ? " invited person hears" : " invited people hear") + " of it")
        if (i.shared) out.push("Shared: others see " + (i.action === "move" && i.to.calendar !== i.calendar ? i.calendar_name + " and " + i.to.calendar_name : i.calendar_name))
        return out
    }
    function verb(a) { return { add: "Add", move: "Move", remove: "Remove" }[a] }

    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: c.divider
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 6
        Text {
            textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: root.open.length === 1 ? "Claude proposes a change" : "Claude proposes " + root.open.length + " changes"
            color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        }
        Text {
            textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: "Faint in the calendar until you accept. Nothing is written before that."
            color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.caption
        }
        Repeater {
            model: root.open
            delegate: Rectangle {
                id: row
                required property var modelData
                required property int index
                readonly property var warn: root.notes(modelData)
                width: col.width
                height: words.implicitHeight + 12
                radius: 8
                color: index === root.keyRow ? root.c.sel : over.hovered ? root.c.hover : "transparent"
                HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.win.showProposalDay((row.modelData.action === "move" ? row.modelData.to.start : row.modelData.start).slice(0, 10)) }
                Text {
                    id: glyph
                    x: 6; y: 7
                    textFormat: Text.PlainText
                    text: Icons.g({ add: "calendar-plus", move: "move-right", remove: "calendar-x" }[row.modelData.action])
                    font.family: Icons.family; font.pixelSize: 15
                    color: row.modelData.action === "remove" ? root.c.danger : root.c.dim
                }
                Column {
                    id: words
                    x: 30; y: 6
                    width: parent.width - x - tools.width - 6
                    spacing: 1
                    Text {
                        textFormat: Text.PlainText
                        width: parent.width
                        elide: Text.ElideRight
                        text: root.verb(row.modelData.action) + " " + row.modelData.title
                        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
                    }
                    Text {
                        textFormat: Text.PlainText
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: root.line(row.modelData)
                        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.caption
                    }
                    // What an added event carries besides: written as it is when accepted, so seen first
                    Repeater {
                        model: row.modelData.action === "add" ? [row.modelData.location, row.modelData.notes].filter(t => t) : []
                        delegate: Text {
                            required property string modelData
                            textFormat: Text.PlainText
                            width: words.width
                            wrapMode: Text.Wrap
                            maximumLineCount: 6
                            elide: Text.ElideRight
                            text: modelData
                            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.caption
                        }
                    }
                    Repeater {
                        model: row.warn
                        delegate: Text {
                            required property string modelData
                            textFormat: Text.PlainText
                            width: words.width
                            wrapMode: Text.Wrap
                            text: modelData
                            color: root.c.warning; font.family: root.c.font; font.pixelSize: Theme.size.caption
                        }
                    }
                }
                Row {
                    id: tools
                    anchors.right: parent.right; anchors.rightMargin: 2; y: 2
                    spacing: 0
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "check"; tip: "Accept this one"; keys: "⏎"; tipAlign: "right"
                        onClicked: root.accept([row.modelData])
                    }
                    AppIconButton {
                        c: root.c
                        enabled: !root.busy
                        glyph: "x"; tip: "Drop it"; keys: "d"; tipAlign: "right"
                        onClicked: root.drop(row.modelData.n)
                    }
                }
            }
        }
        Item { width: 1; height: 4 }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: "check"
            label: root.open.length === 1 ? "Accept" : "Accept all " + root.open.length
            dismissLabel: root.open.length === 1 ? "Drop" : "Drop all"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.open)
            onDismiss: root.drop("all")
        }
    }
}

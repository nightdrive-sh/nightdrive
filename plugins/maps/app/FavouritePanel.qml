import QtQuick
import qs
import qs.kit

// A place saved to Favourites, or a saved one changed: its name, a note and its icon. ⏎ saves (⌘⏎ in the note), Esc leaves it
// as it was, Tab goes on. `target` is the place as Lookup or Favourites has it.
AppPanel {
    id: root
    property var target: null
    readonly property bool isNew: !target || !target.saved
    property string icon: "star"
    // What is written and not saved, for AppDraft; null when nothing is changed from what the panel opened with. By target, not
    // visible: a reload hides the window before the next one has read this
    readonly property var unsaved: target !== null && JSON.stringify(said) !== opened ? { target: target, said: said } : null
    readonly property var said: ({ name: name.text, note: note.text, glyph: icon })
    property string opened: ""

    signal saved(var given, var target, var said)       // given: what Favourites.save takes; the others for begin(), should it fail
    signal removed(var favourite, var said)             // said: what was written and not saved, or null
    signal closed()

    visible: target !== null
    cardWidth: Math.min(500, width - 24)
    spacing: 16
    onOutsideTapped: if (!unsaved) cancel()     // a click beside it doesn't lose what is written

    function begin(place, words) {
        target = place
        name.text = words ? words.name : place.name
        note.text = words ? words.note : place.note || ""
        icon = words ? words.glyph : place.glyph || "star"
        opened = words ? "" : JSON.stringify(said)
        picker.reset()
        name.input.forceActiveFocus()
        name.input.selectAll()
    }
    function cancel() { target = null; closed() }
    function remove() {
        const f = target, words = unsaved ? said : null
        cancel()
        removed(f, words)
    }
    function answer() {
        const words = said.name.trim(), p = target, written = said
        if (!p || !words) { name.input.forceActiveFocus(); return }
        // The address on the card leaves out what is the name already: under another name it is the whole one
        const address = words === p.name ? p.address : p.full && p.full.length ? p.full : p.address
        const given = { name: words, note: said.note.trim(), glyph: icon, address: address || [] }
        // was: what the panel opened with, so what the Hub's sync brought since isn't written over; whole: were it removed since
        const was = { name: p.name, note: p.note || "", glyph: p.glyph || "", address: p.address || [] }
        saved(Object.assign(p.saved ? { key: p.key, was: was, whole: p } : Object.assign({}, p, { key: undefined }), given), p, written)
        target = null
        closed()
    }

    Text {
        textFormat: Text.PlainText
        text: root.isNew ? "Save to Favourites" : "Edit favourite"
        font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
        color: root.c.title
    }
    AppField {
        id: name
        width: parent.width
        c: root.c; label: "Name"
        input.maximumLength: 200
        onAccepted: root.answer()
        onEscaped: root.cancel()
    }
    AppTextArea {
        id: note
        width: parent.width
        c: root.c; label: "Note"; boxHeight: 62
        onSave: root.answer()
        onEscaped: root.cancel()
    }
    IconPicker {
        id: picker
        c: root.c
        width: parent.width
        rows: root.height < 640 ? 2 : 3
        suggested: ["star", "heart", "house", "briefcase", "utensils", "coffee", "beer", "shopping-bag", "dumbbell", "school", "hospital",
                    "trees", "mountain", "waves", "tent", "bed", "train-front", "plane", "ship", "car", "flag", "bookmark", "map-pin"]
        icon: root.icon
        onPicked: name => root.icon = name
        onAccepted: root.answer()
        onEscaped: root.cancel()
        onUp: note.input.forceActiveFocus()
    }
    // One saved can be removed here too: at the left, away from the answers, which are then at the right
    Item {
        width: parent.width
        height: answers.height
        AppButton {
            visible: !root.isNew
            c: root.c; large: true; quiet: true; panelAnswer: true
            glyph: "trash-2"; label: "Remove"; compact: fullWidth + answers.width + 8 > parent.width
            tip: compact ? "Remove from Favourites" : ""; tipAlign: "left"
            onClicked: root.remove()
        }
        Row {
            id: answers
            x: root.isNew ? 0 : parent.width - width
            spacing: 8
            AppButton {
                c: root.c; large: true; strong: true; panelAnswer: true
                glyph: "check"; label: "Save"; cap: "⏎"
                onClicked: root.answer()
            }
            AppButton {
                c: root.c; large: true; panelAnswer: true
                glyph: "x"; label: "Cancel"; cap: "Esc"
                onClicked: root.cancel()
            }
        }
    }
}

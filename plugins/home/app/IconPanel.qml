import QtQuick
import qs
import qs.kit

// An icon for a room or a block (#5068): any of Lucide's, a home's own first. ask(title, icon, then) opens it; then gets
// the chosen name, "" for the one it comes with.
AppPanel {
    id: root
    property string title: ""
    property string icon: ""
    property var then: null
    signal closed()
    visible: then !== null
    cardWidth: 480
    spacing: 14
    readonly property var usual: ["house", "sofa", "cooking-pot", "utensils", "bed-double", "bed-single", "baby", "bath", "shower-head", "toilet",
        "washing-machine", "door-open", "lamp-desk", "monitor", "tv", "book", "gamepad-2", "dumbbell", "shirt", "warehouse", "car", "trees",
        "flower-2", "flame", "armchair", "lamp", "lamp-floor", "lamp-ceiling", "lightbulb", "sun", "moon", "sparkles", "party-popper", "clapperboard",
        "coffee", "fan", "heater", "thermometer", "snowflake", "droplets", "plug", "zap", "blinds", "lock", "bell", "music"]

    function ask(text, now, done) {
        title = text
        icon = now
        then = done
        picker.reset()
        picker.focusField()
    }
    function answer(ok, name) {
        const t = then
        then = null
        if (ok && t) t(name)
        closed()
    }
    onOutsideTapped: answer(false)
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Escape) answer(false)
        else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { if (picker.inGrid) picker.focusField(); else picker.focusGrid() }
        e.accepted = true
    }

    Text {
        width: parent.width
        textFormat: Text.PlainText
        text: root.title
        elide: Text.ElideRight
        color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
    }
    IconPicker {
        id: picker
        c: root.c
        width: parent.width
        rows: root.height < 560 ? 3 : 5
        suggested: root.usual
        icon: root.icon
        onPicked: name => root.icon = name
        onAccepted: root.answer(true, root.icon)
        onEscaped: root.answer(false)
    }
    Flow {
        width: parent.width
        spacing: 8
        AppButton { c: root.c; large: true; strong: true; panelAnswer: true; glyph: "check"; label: "Save"; cap: "⏎"; onClicked: root.answer(true, root.icon) }
        AppButton { c: root.c; large: true; panelAnswer: true; label: "Default"; onClicked: root.answer(true, "") }
        AppButton { c: root.c; large: true; quiet: true; panelAnswer: true; label: "Cancel"; cap: "Esc"; onClicked: root.answer(false) }
    }
}

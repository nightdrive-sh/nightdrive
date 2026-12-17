import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// Over the entries: the least level shown (All, Info, Warnings, Errors; e steps through them) and the words to look
// for (/ or ⌘F; the list narrows as they are typed, Esc clears them). Store.matches applies both.
RowLayout {
    id: root
    required property QtObject c
    required property QtObject store
    property bool compact: false
    readonly property alias field: field
    signal searchDone(bool clear)
    spacing: 14

    // Each part's least level; the store's own may be another (notice), set by nothing here: All then
    readonly property var steps: ["debug", "info", "warning", "error"]
    readonly property int current: Math.max(0, steps.indexOf(store.level))
    function next() { store.level = steps[(current + 1) % steps.length] }

    AppSegments {
        c: root.c
        compact: root.compact
        current: root.current
        options: [
            { label: "All", glyph: "list", tip: "Every level, debug too", keys: "e" },
            { label: "Info", glyph: "info", tip: "Info and up", keys: "e" },
            { label: "Warnings", glyph: "triangle-alert", tip: "Warnings and errors", keys: "e" },
            { label: "Errors", glyph: "circle-x", tip: "Errors only", keys: "e" }
        ]
        onPicked: i => root.store.level = root.steps[i]
    }

    AppSearchField {
        id: field
        Layout.fillWidth: true
        Layout.preferredHeight: 28
        c: root.c
        placeholder: "Filter"
        onEdited: delay.restart()
        onReturnPressed: { delay.stop(); root.store.words = text; root.searchDone(false) }
        onDownPressed: { delay.stop(); root.store.words = text; root.searchDone(false) }
        onEscapePressed: root.searchDone(true)
    }
    // A moment after the last key: each change filters every entry again
    Timer { id: delay; interval: 200; onTriggered: root.store.words = field.text }
}

import QtQuick
import qs
import qs.kit
import "Blocks.js" as Blocks

// A lock: locking is done at once, unlocking always asks (lib/guard.py). Unlocked stands out, as it is the one to notice.
ThingBlock {
    id: root
    readonly property bool locked: usable && thing.state === "locked"
    readonly property string order: Blocks.press(thing)
    value: usable ? Blocks.word(thing.state) : ""
    lit: usable && !locked
    glyphColor: usable && !locked ? Theme.caution : c.dim
    function step(d) { store.things.act(entity, d > 0 ? "unlock" : "lock") }

    AppButton {
        visible: root.order !== ""
        c: root.c
        label: Blocks.VERBS[root.order] || "Lock"
        tip: root.order === "unlock" ? "Asks first" : ""
        keys: "⏎"
        onClicked: { root.clicked(); root.activate() }
    }
}

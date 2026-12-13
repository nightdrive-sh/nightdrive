import QtQuick
import qs.kit

// A scene, a script or a button: one press runs it, and it says so for a moment. One that opens or unlocks something,
// or a script that can't be read, asks first (lib/guard.py).
ThingBlock {
    id: root
    readonly property bool ran: !!store.things.ran[entity]
    says: ran ? "Done" : ""
    glyphColor: ran ? c.ok : c.accent

    AppIconButton {
        c: root.c; glyph: root.ran ? "check" : "play"; glyphSize: 15; tipAlign: "right"
        glyphColor: root.ran ? root.c.ok : root.c.dim
        tip: "Run it"; keys: "⏎"
        onClicked: { root.clicked(); root.activate() }
    }
}

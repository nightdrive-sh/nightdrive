import QtQuick

// A switch, a fan or a helper that is on or off. One named as a door, a gate or a lock asks first (lib/guard.py).
ThingBlock {
    id: root
    readonly property bool on: usable && thing.on
    lit: on
    glyphColor: on ? c.accent : c.dim
    value: usable ? (on ? "On" : "Off") : ""
    function step(d) { store.things.act(entity, d > 0 ? "on" : "off") }

    Toggle { c: root.c; track: root.track; on: root.on; onToggled: { root.clicked(); root.activate() } }
}

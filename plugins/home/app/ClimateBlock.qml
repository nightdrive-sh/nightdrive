import QtQuick
import qs
import qs.kit
import "Blocks.js" as Blocks

// A heating or a cooling: the temperature now and what it does, its target with − and +. One that is off, or keeps
// between two temperatures, has no one target to set.
ThingBlock {
    id: root
    readonly property bool settable: usable && thing.target !== null
    says: thing ? Blocks.heating(thing) : ""
    lit: usable && thing.doing === "heating"
    glyphColor: !usable ? c.faint : thing.doing === "heating" ? Theme.caution : c.dim
    pressable: false
    function activate() {}
    function step(d, toEnd) {
        if (settable) set(toEnd ? (d > 0 ? thing.max : thing.min) : thing.target + d * thing.step)
    }
    function set(v) {
        const t = Blocks.stepped(Math.max(thing.min, Math.min(thing.max, v)), thing.step)
        if (t !== thing.target) store.things.act(entity, "set", t)
    }

    AppIconButton { visible: root.settable; c: root.c; glyph: "minus"; tip: "Cooler"; keys: "←"; tipAlign: "right"; onClicked: { root.clicked(); root.step(-1) } }
    Text {
        visible: root.settable
        width: root.card && root.width < 160 ? 30 : 38; height: 26      // two cards abreast on a 320 px page
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        text: root.settable ? Blocks.num(root.thing.target) + "°" : ""
        color: root.c.text
        font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
        font.features: { "tnum": 1 }
    }
    AppIconButton { visible: root.settable; c: root.c; glyph: "plus"; tip: "Warmer"; keys: "→"; tipAlign: "right"; onClicked: { root.clicked(); root.step(1) } }
}

import QtQuick
import qs
import qs.kit

// Maps' settings (⌘, or `maps settings`): how a route begins, the units and which charging points show. Saved as each is changed (Prefs).
AppPanel {
    id: p
    signal closed()
    visible: false
    cardWidth: Math.min(500, parent ? parent.width - 32 : 500)
    spacing: 20
    readonly property var modes: [""].concat(Prefs.modes)
    readonly property var units: ["", "km", "miles"]
    function open() { visible = true; forceActiveFocus() }
    function close() { visible = false; closed() }
    function next(list, now) { return list[(list.indexOf(now) + 1) % list.length] }
    onOutsideTapped: close()
    Keys.onPressed: e => {
        const held = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (e.key === Qt.Key_Escape || e.key === Qt.Key_Comma && held) close()
        else if (held || e.modifiers & Qt.AltModifier) return
        else if (e.text === "m") Prefs.setMode(next(modes, Prefs.mode))
        else if (e.text === "p") Prefs.setPower(next(Prefs.powers, Prefs.power))
        else if (e.text === "c") Prefs.setPlug(next(Prefs.plugs, Prefs.plug))
        else if (e.text === "u") Prefs.setUnits(next(units, Prefs.units))
        else return
        e.accepted = true
    }

    component Name: Text { textFormat: Text.PlainText; color: p.c.text; font.family: p.c.font; font.pixelSize: Theme.size.body }

    Text { text: "Settings"; color: p.c.title; font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
    Column {
        z: 2
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "A new route goes" } KeyCap { c: p.c; keys: "m" } }
        AppSegments {
            c: p.c
            options: [{ label: "As the last one" }, { label: "By car" }, { label: "By bike" }, { label: "On foot" }]
            current: p.modes.indexOf(Prefs.mode)
            onPicked: i => Prefs.setMode(p.modes[i])
        }
    }
    Column {
        z: 1
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Distances" } KeyCap { c: p.c; keys: "u" } }
        AppSegments {
            c: p.c
            options: [{ label: "As your region", tip: (Prefs.regionImperial ? "Miles" : "Kilometres") + ": Settings › Region" }, { label: "Kilometres" }, { label: "Miles" }]
            current: p.units.indexOf(Prefs.units)
            onPicked: i => Prefs.setUnits(p.units[i])
        }
    }
    Column {
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Charging points of at least" } KeyCap { c: p.c; keys: "p" } }
        AppSegments {
            c: p.c
            options: [{ label: "Any power" }, { label: "50 kW" }, { label: "150 kW" }]
            current: Prefs.powers.indexOf(Prefs.power)
            onPicked: i => Prefs.setPower(Prefs.powers[i])
        }
    }
    Column {
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "With the plug" } KeyCap { c: p.c; keys: "c" } }
        AppSegments {
            c: p.c
            options: [{ label: "Any" }, { label: "CCS" }, { label: "Type 2" }, { label: "CHAdeMO" }]
            current: Prefs.plugs.indexOf(Prefs.plug)
            onPicked: i => Prefs.setPlug(Prefs.plugs[i])
        }
    }
    AppButton {
        c: p.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: p.close()
    }
}

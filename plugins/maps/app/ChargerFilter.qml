import QtQuick
import qs.kit

// Which charging points show, over the map while they are on: the least power and the plug, each a button that opens its choices
AppFloatCard {
    id: root
    required property QtObject chargers
    width: row.width + 16; height: 44           // the search's height, beside it
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        AppButton {
            id: power
            c: root.c; glyph: "zap"; on: Prefs.power > 0
            label: Prefs.power ? Prefs.power + " kW" : "Any power"; tip: "The least power"; keys: "⇧P"; tipAlign: "right"
            onClicked: menu.openFor(power, Prefs.powers.map(p => ({ text: root.chargers.powerWords[p], glyph: p === Prefs.power ? "check" : "", power: p })))
        }
        AppButton {
            id: plug
            c: root.c; glyph: "plug"; on: Prefs.plug !== ""
            label: root.chargers.plugWords[Prefs.plug]; tip: "The plug"; keys: "⇧C"; tipAlign: "right"
            onClicked: menu.openFor(plug, Prefs.plugs.map(p => ({ text: root.chargers.plugWords[p], glyph: p === Prefs.plug ? "check" : "", plug: p })))
        }
    }
    AppMenu {
        id: menu
        c: root.c
        search: false; menuWidth: 190
        function openFor(button, items) { openAt(root, Qt.point(row.x + button.x, root.height + 6), items) }
        onPicked: item => { if (item.plug !== undefined) Prefs.setPlug(item.plug); else Prefs.setPower(item.power) }
    }
}

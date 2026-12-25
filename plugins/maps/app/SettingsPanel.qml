import QtQuick
import qs
import qs.kit

// Maps' settings (⌘, or `maps settings`): Home's and Work's address, the user's electric car, how a route begins, the units, which charging points show
// and whether where this computer is may be looked up.
// Saved as each is changed (Prefs; the addresses are Places, asked by HomeWorkCard; the car's numbers CarPanel).
AppPanel {
    id: p
    required property QtObject favourites
    signal closed()
    signal addressAsked(string which)
    signal carAsked()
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
        else if (e.text === "h") addressAsked("home")
        else if (e.text === "w") addressAsked("work")
        else if (e.text === "y") carAsked()
        else if (e.text === "l") Prefs.setLocate(Prefs.locate !== true)
        else return
        e.accepted = true
    }

    component Name: Text { textFormat: Text.PlainText; color: p.c.text; font.family: p.c.font; font.pixelSize: Theme.size.body }

    Text { text: "Settings"; color: p.c.title; font.family: p.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium }
    Column {
        width: parent.width
        spacing: 8
        Repeater {
            model: p.favourites.kinds
            delegate: Item {
                id: row
                required property var modelData
                readonly property var its: p.favourites.usual(modelData.which)
                width: parent.width; height: change.height
                Row {
                    id: label
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    Name { anchors.verticalCenter: parent.verticalCenter; text: row.modelData.name }
                    KeyCap { c: p.c; keys: row.modelData.which[0] }
                }
                Name {
                    anchors { left: label.right; leftMargin: 14; right: change.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight
                    text: !row.its ? "Not set" : row.its.brief || row.its.lat.toFixed(5) + ", " + row.its.lng.toFixed(5)
                    color: p.c.dim
                }
                AppButton {
                    id: change
                    anchors.right: parent.right
                    c: p.c; label: row.its ? "Change" : "Add address"
                    onClicked: p.addressAsked(row.modelData.which)
                }
            }
        }
    }
    Item {
        width: parent.width; height: other.height
        Row {
            id: mine
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            Name { anchors.verticalCenter: parent.verticalCenter; text: "Your electric car" }
            KeyCap { c: p.c; keys: "y" }
        }
        Name {
            anchors { left: mine.right; leftMargin: 14; right: other.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: Prefs.car ? Prefs.car.name : "None"
            color: p.c.dim
        }
        AppButton {
            id: other
            anchors.right: parent.right
            c: p.c; label: Prefs.car ? "Change" : "Add car"
            tip: Prefs.car ? "" : "A route then tells the charge on arrival"; tipAlign: "right"
            onClicked: p.carAsked()
        }
    }
    Column {
        z: 2
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Default travel mode" } KeyCap { c: p.c; keys: "m" } }
        AppSegments {
            c: p.c
            options: [{ label: "Last used" }, { label: "Car" }, { label: "Bike" }, { label: "Walk" }]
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
            options: [{ label: "Same as region", tip: (Prefs.regionImperial ? "Miles" : "Kilometres") + ", from Settings › Region" }, { label: "Kilometres" }, { label: "Miles" }]
            current: p.units.indexOf(Prefs.units)
            onPicked: i => Prefs.setUnits(p.units[i])
        }
    }
    Column {
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Minimum charging power" } KeyCap { c: p.c; keys: "p" } }
        AppSegments {
            c: p.c
            options: [{ label: "Any" }, { label: "50 kW" }, { label: "150 kW" }]
            current: Prefs.powers.indexOf(Prefs.power)
            onPicked: i => Prefs.setPower(Prefs.powers[i])
        }
    }
    Column {
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Plug type" } KeyCap { c: p.c; keys: "c" } }
        AppSegments {
            c: p.c
            options: Prefs.plugs.map((plug, i) => ({ label: ["Any", "CCS", "Type 2", "CHAdeMO"][i], tip: plug && Prefs.car && Prefs.car.plug === plug ? "Your car's" : "" }))
            current: Prefs.plugs.indexOf(Prefs.plug)
            onPicked: i => Prefs.setPlug(Prefs.plugs[i])
        }
    }
    Column {
        width: parent.width
        spacing: 8
        Row { spacing: 8; Name { anchors.verticalCenter: parent.verticalCenter; text: "Allow Maps to find my location" } KeyCap { c: p.c; keys: "l" } }
        AppSegments {
            c: p.c
            options: [{ label: "On", tip: "When you ask, the names and IDs of nearby Wi-Fi networks are sent to an outside service" }, { label: "Off", tip: "Works only on Wi-Fi linked to an address, such as home" }]
            current: Prefs.locate === true ? 0 : Prefs.locate === false ? 1 : -1
            onPicked: i => Prefs.setLocate(i === 0)
        }
    }
    AppButton {
        c: p.c; large: true; panelAnswer: true
        glyph: "x"; label: "Close"; cap: "Esc"
        onClicked: p.close()
    }
}

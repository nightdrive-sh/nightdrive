import QtQuick
import qs
import qs.kit

// Maps' settings (⌘,, `maps settings`), one page of the kit's AppSettings: Home's and Work's address, how a route begins and its units, the
// user's electric car and which charging points show, and whether where this computer is may be looked up. Each is saved as it is changed
// (Prefs); the addresses are Places, asked by HomeWorkCard, and the car's numbers CarPanel's.
AppSettings {
    id: p
    required property QtObject favourites
    signal closed()
    signal addressAsked(string which)
    signal carAsked()
    visible: false
    function open() { visible = true }
    function close() { visible = false; closed() }
    onCloseAsked: close()
    // The car's button has its letter on it. Home's and Work's have none: h is ← here, as in every app's settings
    keys: e => { if (e.text !== "y" || e.modifiers) return false; carAsked(); return true }

    AppSettingsSection {
        c: p.c; title: "Addresses"
        Repeater {
            model: p.favourites.kinds
            AppSettingsRow {
                id: row
                required property var modelData
                readonly property var its: p.favourites.usual(modelData.which)
                c: p.c
                glyph: modelData.glyph; title: modelData.name
                note: !its ? "Not set" : its.brief || its.lat.toFixed(5) + ", " + its.lng.toFixed(5)
                AppButton { c: p.c; label: row.its ? "Change" : "Add address"; onClicked: p.addressAsked(row.modelData.which) }
            }
        }
    }
    AppSettingsSection {
        c: p.c; title: "Routes"
        AppSettingsRow {
            c: p.c
            glyph: "route"; title: "Default travel mode"
            note: "How a new route starts."
            AppSettingsChoice {
                c: p.c
                options: [{ id: "", name: "Last used" }, { id: "car", name: "Car" }, { id: "bike", name: "Bike" }, { id: "foot", name: "Walk" }]
                value: Prefs.mode
                onChosen: id => Prefs.setMode(id)
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "ruler"; title: "Distances"
            note: Prefs.units ? "" : (Prefs.regionImperial ? "Miles" : "Kilometres") + ", from Settings › Region."
            AppSettingsChoice {
                c: p.c
                options: [{ id: "", name: "Same as region" }, { id: "km", name: "Kilometres" }, { id: "miles", name: "Miles" }]
                value: Prefs.units
                onChosen: id => Prefs.setUnits(id)
            }
        }
    }
    AppSettingsSection {
        c: p.c; title: "Charging"
        AppSettingsRow {
            c: p.c
            glyph: "car"; title: "Your electric car"
            note: Prefs.car ? Prefs.car.name : "Add it to see the charge left on arrival."
            AppButton { c: p.c; label: Prefs.car ? "Change" : "Add car"; cap: "y"; onClicked: p.carAsked() }
        }
        AppSettingsRow {
            c: p.c
            glyph: "zap"; title: "Minimum charging power"
            note: "Which charging points the map shows."
            AppSettingsChoice {
                c: p.c
                options: Prefs.powers.map(kw => ({ id: String(kw), name: kw ? kw + " kW" : "Any" }))
                value: String(Prefs.power)
                onChosen: id => Prefs.setPower(Number(id))
            }
        }
        AppSettingsRow {
            c: p.c
            glyph: "plug"; title: "Plug type"
            note: "Which charging points the map shows."
            AppSettingsChoice {
                c: p.c
                options: Prefs.plugs.map((plug, i) => ({ id: plug, name: ["Any", "CCS", "Type 2", "CHAdeMO"][i], detail: plug && Prefs.car && Prefs.car.plug === plug ? "Your car’s" : "" }))
                value: Prefs.plug
                onChosen: id => Prefs.setPlug(id)
            }
        }
    }
    AppSettingsSection {
        c: p.c; title: "Location"
        // What is sent, and that it goes to someone else, is always in sight here, as turning it on answers HereAsk's question too
        AppSettingsRow {
            c: p.c
            glyph: "locate-fixed"; title: "Find my location"
            note: "When you ask, the names and IDs of nearby Wi\u2011Fi networks, and the cell of a mobile modem, are sent to an outside service. Nothing is sent on Wi\u2011Fi linked to an address, such as home."
            AppSettingsSwitch { c: p.c; on: Prefs.locate === true; onToggled: Prefs.setLocate(Prefs.locate !== true) }
        }
    }
}

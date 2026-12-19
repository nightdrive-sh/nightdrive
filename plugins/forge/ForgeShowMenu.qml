import QtQuick
import qs

// What Forge's top bar module shows while a print runs (#5497): a right click on its icon opens this (module.jsonc's
// rightMenu). The choice is a shared setting, forge.json's "bar" (the same on every machine), read by ./status at each
// update; a pick updates the module once it is written. ./status says how each looks.
Column {
    id: m
    width: parent ? parent.width : 280
    spacing: 2
    signal close()
    readonly property int preferredWidth: 300

    NdSettings { id: settings; area: "forge" }
    readonly property string mode: settings.values.bar || "both"
    readonly property var modes: [
        { id: "both",     label: "Percent and time left",       detail: "13% · 1 h 49 min" },
        { id: "percent",  label: "Percent",                     detail: "13%" },
        { id: "time",     label: "Time left",                   detail: "1 h 49 min" },
        { id: "halfhour", label: "Time left by the half hour",  detail: "2 h" },
        { id: "icon",     label: "Icon only",                   detail: "" }
    ]

    MenuHeader { width: parent.width; title: "Forge in the bar" }
    Repeater {
        model: m.modes
        MenuRow {
            required property var modelData
            width: m.width
            label: modelData.label
            detail: modelData.detail
            active: m.mode === modelData.id
            checkIcon: m.mode === modelData.id ? "check" : ""
            // Written by ndsettings.py, which outlives the menu that closes now (NdSettings' write would go with it), and
            // the module updated once it is in. "both" is the default: unset, not written, so it follows a new default.
            onClicked: {
                TopBar.run("python3 -I ~/.config/hypr/scripts/ndsettings.py set forge bar=" + (modelData.id === "both" ? "" : modelData.id), "forge")
                m.close()
            }
        }
    }
}

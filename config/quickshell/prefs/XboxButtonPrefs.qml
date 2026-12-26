import QtQuick
import Quickshell
import qs

// The controller's Xbox button (#5946): what a press opens, and what holding it does. The choices are Controllers' own
// (plugins/controllers: controllers.json's "xbox.guide" and "xbox.hold"), installed or not, so the two never disagree;
// hypr/scripts/xbox_button.py reads the same. Controllers may have given the button something else, which then shows
// here by its word there.
Scope {
    id: p
    readonly property bool controllers: Plugins.has("controllers")       // then the Launcher can be moved in with it
    readonly property var own: ({ "xbox.guide": "desktop.games", "xbox.hold": "desktop.bigpicture" })
    // The setting has "" for nothing; a choice's id can't be empty
    readonly property var actions: [["desktop.games", "Games"], ["desktop.bigpicture", "Big Picture"]]
        .concat(controllers ? [["desktop.launcher", "Launcher"]] : [], [["nothing", "Nothing"]])
    NdSettings { id: saved; area: "controllers" }

    function value(key) {
        const v = saved.values[key]
        if (v === undefined) return own[key]
        if (v === "") return "nothing"
        return controllers || actions.some(a => a[0] === v) ? v : own[key]     // as xbox_button.py's choice()
    }
    function options(key) {
        const v = value(key), all = actions.map(a => ({ id: a[0], name: a[1], detail: a[0] === own[key] ? "Default" : "" }))
        return all.some(o => o.id === v) ? all : all.concat([{ id: v, name: "Another, from Controllers", detail: "" }])
    }
    function name(key) { return (options(key).find(o => o.id === value(key)) || {}).name || "" }
    function set(key, v) {
        if (v === value(key)) return
        const change = {}
        change[key] = v === own[key] ? null : v === "nothing" ? "" : v
        saved.set(change)
    }
}

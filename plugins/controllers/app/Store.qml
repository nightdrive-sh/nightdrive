import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Actions.js" as Actions

// What the window shows, from ../bin/controllers: the devices' drawings (which stay as they are), each control's action
// (given), this computer's levels and what Home Assistant has (things). What moves by itself comes from the service's
// state file: who has the device, its knobs' levels, its pads' lights. put() gives a control an action through the
// command, shown at once; the service follows the settings itself, so nothing is told to it. A change made elsewhere (the
// command, another computer's through sync) shows as the settings change.
Item {
    id: root
    readonly property string home: Quickshell.env("HOME")
    readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR") || ""

    property var devices: []            // drawings only: rebuilt when a device file changes, not with an action
    property var given: ({})            // "launchkey-mk3.knob1" → { action, own, kept }
    property var kinds: ({})            // the actions there are, by id
    property var levels: ({})           // an action → its level now, 0–100
    property var things: ({})           // Home Assistant's, by id
    property string homeError: ""       // why it didn't answer; "none": it isn't set up
    property bool homeAsked: false      // it has answered, or not, once
    property bool loaded: false
    property var live: ({})             // a device's id → its part of the service's state
    property bool running: false        // the service
    signal failed(string why)

    AppCli { id: cli; command: [Quickshell.shellDir + "/../bin/controllers"]; failure: "Couldn't change it" }
    AppCli { id: slow; command: cli.command }      // Home Assistant's answer takes its time: a change doesn't wait for it

    function load(then) {
        cli.run(["drawing"], (d, err) => {
            if (!d) { root.failed(err); return }
            const actions = {}, map = {}
            for (const a of d.actions) actions[a.id] = a
            for (const dev of d.devices) for (const c of dev.controls) {
                map[dev.id + "." + c.id] = { action: c.action, own: c.own, kept: c.kept }
                delete c.action; delete c.own; delete c.kept
            }
            if (JSON.stringify(actions) !== JSON.stringify(kinds)) kinds = actions
            if (JSON.stringify(map) !== JSON.stringify(given)) given = map
            if (JSON.stringify(d.devices) !== JSON.stringify(devices)) devices = d.devices
            loaded = true
            if (then) then()
        })
    }
    // The levels and Home Assistant's things as they are now
    function refresh() {
        slow.run(["levels"], d => { if (d) levels = Object.assign({}, levels, d) })
        slow.run(["things"], (d, err) => {
            homeAsked = true
            homeError = d ? d.home : err
            if (!d || d.home) return
            const map = {}, now = Object.assign({}, levels)
            for (const t of d.things) { map[t.id] = t; if (t.dim) now["ha.dim:" + t.id] = t.bright }
            things = map
            levels = now
        })
    }
    Component.onCompleted: { load(); refresh() }

    function action(device, control) { const g = given[device + "." + control]; return g ? g.action : "" }
    function own(device, control) { const g = given[device + "." + control]; return !!g && g.own }
    function entry(device, control) { return Actions.entry(action(device, control), kinds, things) }
    // What put() takes to have it as it is now again
    function before(device, control) {
        const g = given[device + "." + control]
        return !g || !g.own ? null : g.kept ? { kept: g.kept } : g.action
    }
    // How many of a device's controls do something
    function count(device) { return device.controls.filter(c => action(device.id, c.id)).length }

    // action: "" for none, null for the one it came with, { kept } for one this version doesn't know (window.py). Shown at once, and as it is in the settings if it fails
    function put(device, control, action) {
        const map = Object.assign({}, given), kept = action && action.kept
        map[device.id + "." + control.id] = { action: action === null ? control.start : kept ? "" : action, own: action !== null, kept: kept || undefined }
        given = map
        const args = kept ? ["restore", device.id, control.id, kept] : action === null ? ["reset", device.id, control.id] : ["set", device.id, control.id, action || "none"]
        cli.run(args, (d, err) => { if (err) { root.failed(err); root.load() } })
    }
    function enable() { cli.run(["enable"], (d, err) => { if (err) root.failed(err) }) }

    // The settings changed: read through the command, which knows what a value may be. Its own writes come here too, and
    // while more of them wait the file is behind what the window shows
    NdSettings { area: "controllers"; onValuesChanged: if (root.loaded) settle.restart() }
    Timer { id: settle; interval: 60; onTriggered: if (cli.busy) restart(); else root.load() }

    // The service's state ------------------------------------------------------------------------------------------
    function state(device) { return !running ? "off" : (live[device] || {}).state || "absent" }
    function held(device) { return running && (live[device] || {}).state === "held" }
    function take(text) {
        let got = null
        try { got = JSON.parse(text) } catch (e) { return }     // half written: it is replaced whole, so never
        const map = {}, now = {}
        for (const d of got.devices || []) {
            map[d.id] = d
            const before = (live[d.id] || {}).levels || {}
            // A knob's level only as it changes: it stays in the state after something else has moved the level
            for (const c in d.levels || {}) if (d.levels[c] !== before[c]) now[action(d.id, c)] = d.levels[c]
        }
        live = map
        running = true
        if (Object.keys(now).length) levels = Object.assign({}, levels, now)
    }
    FileView {
        id: file
        path: root.runtime ? root.runtime + "/nightdrive/controllers.json" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: root.take(text())
        onLoadFailed: { root.running = false; root.live = ({}) }
    }
}

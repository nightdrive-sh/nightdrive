import QtQuick
import Quickshell
import qs

// How bright the screen and the keyboard are (hypr/scripts/brightness: 0…1 on the eye's curve) and night light
// (hypr/scripts/nightlight). A slider's value is written at most every 60 ms while it is dragged.
Scope {
    id: p
    property bool active: false            // it shows: follow the brightness keys
    property real screen: -1               // -1 = no backlight (a VM, an external screen alone), or not read yet
    property real keys: -1
    property string night: ""              // on | off
    signal changing()                      // a value that shows is about to change
    signal found()                         // the screen's first reading

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts"
    readonly property string script: scripts + "/brightness"
    function read() { screenProc.read(); keysProc.read(); nightProc.read() }

    // which: "keys", or the screen
    property real pendingScreen: -1
    property real pendingKeys: -1
    function set(v, which) {
        changing()
        if (which === "keys") { keysProc.changed(); keys = v; pendingKeys = v }
        else { screenProc.changed(); screen = v; pendingScreen = v }
        if (!apply.running) apply.start()
    }
    function write() {
        if (pendingScreen >= 0) Quickshell.execDetached([script, "screen", String(Math.round(pendingScreen * 100)), "--quiet"])
        if (pendingKeys >= 0) Quickshell.execDetached([script, "kbd", String(Math.round(pendingKeys * 100)), "--quiet"])
        pendingScreen = -1; pendingKeys = -1
    }
    Timer { id: apply; interval: 60; onTriggered: p.write() }
    Component.onDestruction: write()

    // The brightness keys' own step: the script knows which percent really changes the panel
    function step(dir, which) {
        if (stepProc.running) return       // a held key: its next repeat goes on from the new value
        const kbd = which === "keys"
        ;(kbd ? keysProc : screenProc).changed()
        stepProc.kbd = kbd
        stepProc.command = [script, kbd ? "kbd" : "screen", dir > 0 ? "up" : "down", "--quiet"]
        stepProc.running = true
    }
    function setNight(on) {
        nightProc.changed()
        changing()
        night = on ? "on" : "off"
        Quickshell.execDetached([scripts + "/nightlight", night])
    }

    // The script's answer, or -1: it fails without a backlight
    function level(text) { const j = text.match(/"brightness": (\d+)/); return j ? parseInt(j[1]) / 100 : -1 }
    function took(which, v) {
        const old = p[which]
        if (v === old) return
        if (old >= 0) changing()
        p[which] = v
        if (old < 0 && which === "screen") found()
    }
    Sh {
        id: stepProc
        property bool kbd: false
        onResult: text => { const v = p.level(text); if (v >= 0) p.took(kbd ? "keys" : "screen", v) }
    }
    Reading { id: screenProc; command: [p.script, "screen"]; onFound: text => p.took("screen", p.level(text)) }
    Reading { id: keysProc; command: [p.script, "kbd"]; onFound: text => p.took("keys", p.level(text)) }
    Reading {
        id: nightProc
        command: [p.scripts + "/nightlight", "status"]
        onFound: text => {
            const v = text.trim()
            if (v === p.night) return
            if (p.night !== "") p.changing()
            p.night = v
        }
    }
    Timer { interval: 2000; repeat: true; running: p.active; onTriggered: { screenProc.poll(); keysProc.poll(); nightProc.poll() } }
}

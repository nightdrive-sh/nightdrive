import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Game Mode (hypr/scripts/game-mode): off, on while a game runs, or always
Scope {
    id: p
    property var status: null              // { state: on|off, mode, available, games }, null until read
    signal done()
    // The script's words, theirs here and what each does
    readonly property var modes: [["off", "Off", "The CPU saves power as usual"],
                                  ["playing", "While playing", "On only while a game runs"],
                                  ["always", "Always", "On until you turn it off"]]
    readonly property string about: "Disables CPU power saving, so games stutter less. Consumes more power and battery"
    readonly property bool available: status !== null && status.available === true
    readonly property bool games: status !== null && status.games === true      // the Games app is on: it tells when one runs
    readonly property string mode: status ? status.mode : ""
    readonly property string name: (modes.find(m => m[0] === mode) || [])[1] || ""
    readonly property bool onNow: mode === "playing" && status.state === "on"
    readonly property bool busy: setProc.running

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/game-mode"
    function read() { reader.reread() }
    function set(v) {
        if (busy || v === mode) return
        // One of modes' words: safe in the script as it is
        setProc.script = 'set -- "$HOME/.config/hypr/scripts/game-mode" ' + v + " --by launcher\n" + Lasting.RUN       // Settings, for the rules that ask who (docs/signals.md)
        setProc.running = true
    }
    Sh {
        id: reader
        command: [p.script, "status", "--json"]
        onResult: text => {
            try { p.status = JSON.parse(text) } catch (e) { p.status = null }
            p.done()
        }
    }
    // A rule may hold or cancel the change, so what came of it is read again
    Sh { id: setProc; onResult: reader.reread() }
}

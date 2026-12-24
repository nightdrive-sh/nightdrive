import QtQuick
import Quickshell
import qs

// The notifications' sounds and the desktop's own (hypr/scripts/sounds), and which of the desktop's alerts show: the
// internet connection's (net-watch) and failed services' (fumon). Turned on or chosen, a sound plays, to hear it.
Scope {
    id: p
    property string regular: ""            // the sounds' file names, or none; "" = not read yet
    property string urgent: ""
    property string system: ""             // on | off, as the ones below; "" = not read yet (shown on)
    property string volume: ""             // the volume keys' tick
    property string level: ""              // how loud they all play, % of the output's volume
    property string netWatch: ""           // "No internet" / "Back online"
    property string fumon: ""              // uwsm's failed unit monitor: on | off | none (not on this machine)
    readonly property bool hasFumon: fumon === "on" || fumon === "off"      // only where uwsm has it (up to 0.26)
    signal soundsDone()

    // File name, shown name, icon
    readonly property var choices: ({
        regular: [["plip", "Plip", "bell"], ["drop", "Drop", "bell"], ["tick", "Tick", "bell"], ["retro", "Retro", "bell"], ["glass", "Glass", "bell"]],
        urgent: [["double-plip", "Double plip", "bell-ring"], ["plip-fall", "Falling plip", "bell-ring"], ["synth-fall", "Synth fall", "bell-ring"],
                 ["arpeggio", "Arpeggio", "bell-ring"], ["pulse", "Pulse", "bell-ring"]]
    })
    readonly property var defaults: ({ regular: "plip", urgent: "double-plip" })
    readonly property var levels: ["100", "80", "60", "40"]
    function choicesOf(which) { return choices[which].concat([["none", "None", "bell-off"]]) }
    function nameOf(which, v) { return (choicesOf(which).find(t => t[0] === v) || [])[1] }

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts"
    readonly property string sounds: scripts + "/sounds"
    readonly property string files: Quickshell.env("HOME") + "/.local/share/nightdrive/sounds/"
    function readSounds() { soundsProc.read() }
    function readAlerts() { netWatchProc.read(); fumonProc.read() }

    function setSound(which, v) {
        soundsProc.changed()
        if (which === "regular") regular = v; else urgent = v
        Quickshell.execDetached(["bash", "-c", '"$1" "$2" "$3" && "$1" play "$2"', "_", sounds, which, v])
    }
    function setLevel(v) {
        soundsProc.changed()
        level = v
        Quickshell.execDetached(["bash", "-c", '"$1" level "$2" && "$1" file "$3"', "_", sounds, v, files + "regular/plip.wav"])
    }
    function setSystem(on) { system = on ? "on" : "off"; turn("system", on, "screenshot") }
    function setVolume(on) { volume = on ? "on" : "off"; turn("volume", on, "volume") }
    function turn(key, on, event) {
        soundsProc.changed()
        Quickshell.execDetached(["bash", "-c", '"$1" "$2" "$3" && [ "$3" = on ] && "$1" event "$4"', "_", sounds, key, on ? "on" : "off", event])
    }
    function setNetWatch(on) { netWatchProc.changed(); netWatch = on ? "on" : "off"; Quickshell.execDetached([scripts + "/net-watch", netWatch]) }
    function setFumon(on) { fumonProc.changed(); fumon = on ? "on" : "off"; Quickshell.execDetached([scripts + "/fumon", fumon]) }
    // Heard without choosing it
    function listen(which, v) { Quickshell.execDetached([sounds, "play", which, v]) }
    function listenEvent(key) { Quickshell.execDetached([sounds, "file", files + (key === "volume" ? "system/volume" : "system/screenshot") + ".wav"]) }

    Reading {
        id: soundsProc
        script: 's="$HOME/.config/hypr/scripts/sounds"; "$s" regular; "$s" urgent; "$s" system; "$s" volume; "$s" level'
        onFound: text => {
            const f = text.trim().split("\n")
            p.regular = f[0] || ""
            p.urgent = f[1] || ""
            p.system = f[2] || ""
            p.volume = f[3] || ""
            p.level = f[4] || ""
            p.soundsDone()
        }
    }
    Reading {
        id: netWatchProc
        script: '"$HOME/.config/hypr/scripts/net-watch" status'
        onFound: text => p.netWatch = text.trim()
    }
    Reading {
        id: fumonProc
        script: '"$HOME/.config/hypr/scripts/fumon" status'
        onFound: text => p.fumon = text.trim()
    }
}

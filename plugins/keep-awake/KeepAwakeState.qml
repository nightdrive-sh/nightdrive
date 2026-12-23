import QtQuick
import Quickshell
import qs

// What bin/keep-awake says and does, for its top bar menu (KeepAwakeMenu.qml) and its launcher page (KeepAwakeLevels.qml).
Scope {
    id: k
    readonly property string cmdPath: Qt.resolvedUrl("bin/keep-awake").toString().replace(/^file:\/\//, "")
    readonly property var choices: [{ min: 0, label: "Until turned off" }, { min: 60, label: "1 hour" },
                                    { min: 120, label: "2 hours" }, { min: 240, label: "4 hours" },
                                    { min: 480, label: "8 hours" }]
    property bool on: false
    property int until: 0                     // epoch seconds; 0 = until turned off
    property int minutes: 0                   // the choice it was turned on with
    property string held: ""                  // why programs keep it from sleeping by themselves (keep-awake hold), on or off
    readonly property string heldText: held ? "On while " + held + (on ? "." : ". The screen may still turn off.") : ""
    signal changed()                          // a command of ours has run

    function clock(ms) { return Qt.formatTime(new Date(ms), "HH:mm") }
    function current(c) { return on && minutes === c.min }
    // When a choice picked at `now` ends; the current one keeps its own end
    function ends(c, now) { return c.min ? "until " + clock(current(c) ? until * 1000 : now + c.min * 60000) : "" }
    function read() { status.running = true }
    function toggle() { run([on ? "off" : "on"]) }
    function pick(min) { run(["on", String(min)]) }
    function run(args) { cmd.command = [cmdPath].concat(args); cmd.running = true }

    Sh {
        id: status
        command: [k.cmdPath, "status"]
        onResult: text => {
            try { const j = JSON.parse(text); k.on = j.on; k.until = j.until; k.minutes = j.minutes; k.held = j.holds.map(h => h.why).join(", ") } catch (e) { k.on = false }
        }
    }
    Sh { id: cmd; onResult: { k.changed(); k.read() } }
}

import QtQuick
import Quickshell
import qs

// Lan Mouse's menu › Start: manually, at login, or at one of the places (`nightdrive places`), each a row; the checked
// one is `lanmouse status`'s start. Picking one runs `lanmouse start-at`, which makes or removes its rules
// (lib/start_at.py). Without places, a note says where they are made.
Column {
    id: s
    spacing: 2
    property string cmdPath: ""
    property var choice: null        // {mode, place}
    property var places: []          // the places' names
    property string error: ""
    signal changed()

    function picked(mode, place) {
        return s.choice !== null && s.choice.mode === mode && (mode !== "place" || s.choice.place === place)
    }
    // A script, not a command: Sh sets exitCode and passes on stderr only for one. The place's name is the user's, so
    // it goes in single quotes, each of its own closed and reopened around an escaped one
    function quote(t) { return "'" + String(t).replace(/'/g, "'\\''") + "'" }
    function pick(arg) { cmd.script = s.quote(s.cmdPath) + " start-at " + s.quote(arg) + " 2>&1"; cmd.running = true }

    Component.onCompleted: list.running = true
    Sh {
        id: list
        command: [Quickshell.env("HOME") + "/.local/bin/nightdrive", "places", "list", "--json"]
        onResult: text => {
            try { s.places = (JSON.parse(text).places || []).map(p => p.name) } catch (e) { s.places = [] }
        }
    }
    Sh {
        id: cmd
        onResult: text => { s.error = cmd.exitCode !== 0 ? text.trim() : ""; s.changed() }
    }

    MenuSection { width: parent.width; title: "Start" }
    MenuRow {
        width: parent.width
        icon: "hand"
        label: "Manually"
        checkIcon: s.picked("manual", "") ? "check" : ""
        onClicked: s.pick("manual")
    }
    MenuRow {
        width: parent.width
        icon: "log-in"
        label: "At login"
        checkIcon: s.picked("login", "") ? "check" : ""
        onClicked: s.pick("login")
    }
    Repeater {
        model: s.places
        delegate: MenuRow {
            required property var modelData
            width: s.width
            icon: "map-pin"
            label: "At " + modelData
            detail: "off on leaving"
            checkIcon: s.picked("place", modelData) ? "check" : ""
            onClicked: s.pick(modelData)
        }
    }
    MenuNote { width: parent.width; text: s.places.length ? "" : "Places to start at are made with nightdrive places add." }
    MenuNote { width: parent.width; variant: "danger"; text: s.error }
}

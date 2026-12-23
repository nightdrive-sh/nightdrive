import QtQuick
import Quickshell
import qs
import qs.kit

// Lan Mouse: sharing on or off (the header's switch), the computers it shares with and where the pointer is (a click
// turns one on or off until Lan Mouse restarts), trouble with its capture, when it starts (LanMouseStart.qml), and its
// own window for adding a computer. bin/lanmouse does the work; this reads `lanmouse status --json`.
Column {
    id: m
    width: parent ? parent.width : 320
    spacing: 8
    signal close()

    readonly property string cmdPath: Qt.resolvedUrl("bin/lanmouse").toString().replace(/^file:\/\//, "")
    property var st: null            // lanmouse status --json
    property string error: ""
    property string failed: ""       // the last command's error, till the next one: a read clears only `error`
    readonly property bool on: st !== null && st.running
    readonly property var sideIcon: ({ left: "arrow-left", right: "arrow-right", top: "arrow-up", bottom: "arrow-down" })

    function run(args) { m.failed = ""; cmd.run([m.cmdPath].concat(args)) }
    function crossed(p) {
        if (p.here) return "in use now"
        if (!p.active) return "off"
        return m.st.crossed_at ? "last " + Regional.format(new Date(m.st.crossed_at * 1000), "time") : (p.side || "")
    }

    Component.onCompleted: status.running = true
    // Often while open: the pointer's crossings are what the rows show
    Timer { interval: 2000; repeat: true; running: true; onTriggered: status.running = true }

    Sh {
        id: status
        command: [m.cmdPath, "status", "--json"]
        onResult: text => {
            let v
            try { v = JSON.parse(text) } catch (e) { m.error = text.trim() || "lanmouse status failed"; return }
            if (JSON.stringify(v) !== JSON.stringify(m.st)) m.st = v   // every 2 s: the same rows stay
            m.error = v.error || ""
        }
    }
    // One at a time, in order: a click while one runs would be lost otherwise
    ShQueue {
        id: cmd
        onDone: (job, text, code) => { if (code !== 0) m.failed = text.trim(); status.running = true; TopBar.refresh("lan-mouse") }
    }

    MenuHeader {
        width: parent.width
        title: "Lan Mouse"
        subtitle: m.st && m.st.off ? "turned off" : ""
        showToggle: !(m.st && m.st.off)
        checked: m.on
        onToggled: m.run([m.on ? "stop" : "start"])
    }

    MenuNote { variant: "danger"; text: m.failed || m.error }
    MenuNote {
        variant: "warning"
        text: !m.on || !m.st ? "" : m.st.trouble === "gave_up"
              ? "The mouse can't cross: restarting Lan Mouse didn't help. Turn it off and on, or log out and back in."
              : m.st.trouble === "capture_lost" ? "Lan Mouse's capture had stopped and it was restarted." : ""
    }
    MenuNote {
        text: !m.st ? "" : m.st.off ? "Turned off as a plugin: Launcher › System › Install › Plugins › Lan Mouse turns it on."
              : !m.on || m.st.peers.length ? "" : "No computer yet: add one in Lan Mouse's window, and this computer on the other one."
    }

    MenuSection { title: "Computers"; visible: m.on && m.st.peers.length > 0 }
    // The way back when the other side's edge doesn't send the pointer back (#5404): learnt here beforehand, as this
    // menu can't be opened with the mouse and keyboard on the other computer
    MenuNote {
        text: m.on && m.st.peers.length ? "Pointer stuck over there? " + m.st.release_keys + " together on this keyboard brings it back." : ""
    }
    Column {
        width: parent.width
        spacing: 2
        visible: m.on
        Repeater {
            model: m.on ? m.st.peers : []
            delegate: MenuRow {
                required property var modelData
                width: m.width
                icon: m.sideIcon[modelData.side] || "monitor"
                label: modelData.name
                detail: m.crossed(modelData)
                active: modelData.here
                checkIcon: modelData.active ? "check" : ""
                onClicked: m.run([modelData.active ? "deactivate" : "activate", String(modelData.id)])
            }
        }
    }

    LanMouseStart {
        width: parent.width
        visible: m.st !== null && !m.st.off
        cmdPath: m.cmdPath
        choice: m.st ? m.st.start : null
        onChanged: { status.running = true }
    }

    MenuButton {
        width: parent.width
        visible: m.st !== null && !m.st.off
        gap: 10
        icon: "external-link"
        label: "Open Lan Mouse…"
        onClicked: { Quickshell.execDetached([m.cmdPath, "window"]); m.close() }
    }
}

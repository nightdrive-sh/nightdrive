import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Forge: the print on the printer, as `nightforge status --json` gives it every few seconds while the menu is open. The
// camera's picture, or without a camera the print's own, how far it is and when it is ready, Pause, Claude's watch over it
// (#4477) and Stop. Stop asks by its second click, as there is no going on from it. The rest is in the window (Open Forge).
Column {
    id: m
    width: parent ? parent.width : 320
    spacing: 8
    signal close()
    readonly property int preferredWidth: 340

    readonly property string nightforge: decodeURIComponent(Qt.resolvedUrl("bin/nightforge").toString().replace(/^file:\/\//, ""))
    property var st: null                       // status --json
    property string error: ""
    property bool readFailed: false             // error is the status read's, which the next good read clears (#4790)
    property string doing: ""                   // pause, resume or stop, until the printer shows it
    readonly property bool busy: st !== null && st.busy
    readonly property bool paused: busy && st.state === "paused"
    readonly property bool timed: busy && st.left !== null
    readonly property var watch: busy && st.guard ? st.guard : null

    readonly property string word: !st ? "" : ({ unset: "Not set up", offline: "Not answering", off: "Off", idle: "Free",
        printing: "Printing", paused: "Paused", error: "Error" })[st.state] || st.state
    // As the window says it (app/Store.qml)
    function duration(s) {
        const min = Math.max(1, Math.round(s / 60))
        return min < 60 ? min + " min" : Math.floor(min / 60) + " h" + (min % 60 ? " " + min % 60 + " min" : "")
    }
    function ready(s) { return Regional.format(new Date(Regional.now.getTime() + s * 1000), "time") }
    function fileUrl(path) { return path ? "file://" + path.split("/").map(encodeURIComponent).join("/") : "" }

    // --- The printer ---
    function refresh() { if (!reader.running) reader.running = true }
    Timer { interval: 3000; repeat: true; running: true; triggeredOnStart: true; onTriggered: m.refresh() }
    Sh {
        id: reader
        command: [m.nightforge, "status", "--json"]
        onResult: text => {
            try { m.st = JSON.parse(text) } catch (e) { if (!m.error) { m.error = "nightforge didn't answer"; m.readFailed = true }; return }
            if (m.readFailed) { m.error = ""; m.readFailed = false }    // an act's error stays until the next act
            if (!m.busy) m.stopArmed = false
        }
    }
    function act(what, more) {
        if (doing) return
        doing = what
        error = ""
        readFailed = false
        changer.command = [nightforge, what, "--json"].concat(more || [])
        changer.running = true
    }
    Process {
        id: changer
        stderr: StdioCollector { id: said }
        onExited: code => {
            m.doing = ""
            if (code !== 0) {
                m.readFailed = false
                const t = said.text.trim().replace(/^nightforge: /, "")
                m.error = t ? t.charAt(0).toUpperCase() + t.slice(1) : "The printer didn't take it"
            }
            m.refresh()
            TopBar.refresh("forge")
        }
    }
    property bool stopArmed: false
    Timer { id: disarm; interval: 4000; onTriggered: m.stopArmed = false }
    function stop() {
        if (!stopArmed) { stopArmed = true; disarm.restart(); return }
        stopArmed = false
        act("stop")
    }

    // --- The camera: a still every 2 s; a printer without one is asked only now and then ---
    // The last still is kept between openings (in memory, gone at logout), so that the menu opens on it at once, with its
    // age, instead of on the print's own picture (a camera's thumb.jpg of an earlier print of it) and a jump to the
    // camera's shape when the first new one comes (#5561). Whether there is a camera and its shape are remembered on disk,
    // so the picture's place has its height from the first frame.
    readonly property string runDir: Quickshell.env("XDG_RUNTIME_DIR") || Quickshell.env("HOME") + "/.cache"
    readonly property string shotFile: runDir + "/nightforge-menu.jpg"
    FileView { id: shape; path: (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache") + "/nightforge-menu-camera.json"; blockLoading: true; printErrors: false }
    FileView { id: lastShot; path: m.runDir + "/nightforge-menu.json"; blockLoading: true; printErrors: false }
    function readJson(view) { try { return JSON.parse(view.text()) || {} } catch (e) { return {} } }
    readonly property real stillMaxAge: 15 * 60000      // older than this, the bed may well look otherwise: not shown
    property string shot: ""                    // the latest still, a new address each time so that it is read again
    property real shotAt: 0                     // when it was taken (ms)
    property string shotOf: ""                  // the print it is of
    property real now: Date.now()
    property int shots: 0
    property bool noCamera: false
    property bool hasCamera: false              // as remembered: until the first answer, a place for its picture
    property real ratio: 0.5625                 // the camera's height to width, as remembered
    readonly property bool live: shot !== "" && now - shotAt < 10000
    readonly property string age: { const s = (now - shotAt) / 1000; return s < 60 ? Math.max(1, Math.round(s)) + " s ago" : duration(s) + " ago" }
    Component.onCompleted: {
        const sh = readJson(shape), last = readJson(lastShot)
        hasCamera = sh.camera === true
        noCamera = sh.camera === false
        if (sh.ratio > 0.2 && sh.ratio < 3) ratio = sh.ratio
        if (hasCamera && last.at > 0 && Date.now() - last.at < stillMaxAge) {
            shotAt = last.at; shotOf = last.print || ""
            shot = fileUrl(shotFile) + "?0"
        }
    }
    function remember(camera, r) {
        if (camera === hasCamera && Math.abs(r - ratio) < 0.001 && shape.text() !== "") return
        hasCamera = camera; ratio = r
        shape.setText(JSON.stringify({ camera: camera, ratio: r }) + "\n")
    }
    onBusyChanged: if (!busy) shot = ""
    // A still of another print isn't this one's, however new
    onStChanged: if (shots === 0 && shot !== "" && st && st.busy && shotOf !== (st.name || "")) shot = ""
    Timer { interval: 1000; repeat: true; running: m.shot !== ""; onTriggered: m.now = Date.now() }
    Timer {
        interval: m.noCamera ? 30000 : 2000
        repeat: true; running: m.busy; triggeredOnStart: true
        onTriggered: if (!camera.running) camera.running = true
    }
    Process {
        id: camera
        command: [m.nightforge, "camera", m.shotFile]
        stderr: StdioCollector { id: cameraSaid }
        onExited: code => {
            m.noCamera = code !== 0
            if (code !== 0) {
                // Without a camera, the print's picture; one that stops answering leaves its last still with its age
                if (/has no camera/.test(cameraSaid.text)) { m.shot = ""; m.remember(false, m.ratio) }
                return
            }
            if (!m.busy) return
            m.now = m.shotAt = Date.now()
            m.shotOf = m.st.name || ""
            m.shot = m.fileUrl(m.shotFile) + "?" + (++m.shots)
            lastShot.setText(JSON.stringify({ at: m.shotAt, print: m.shotOf }) + "\n")
        }
    }

    MenuHeader {
        width: parent.width
        title: m.st && m.st.printer || "Forge"
        subtitle: m.word
    }
    MenuNote {
        width: parent.width
        variant: m.error !== "" || (m.st && m.st.state === "error") ? "danger" : "dim"
        text: m.error !== "" ? m.error
            : !m.st ? (m.shot !== "" ? "" : "Asking the printer…")     // not over a kept still: it would move when it goes
            : m.busy ? ""
            : m.st.state === "unset" ? "No printer yet: Open Forge and press ⌘, to set it up."
            : m.st.state === "offline" ? "The printer's server doesn't answer."
            : m.st.state === "off" ? "The printer is off, or not connected to its server."
            : m.st.state === "error" ? m.st.message || "The printer has an error."
            : m.st.done && m.st.name ? m.st.name + " is ready." : "Nothing is being printed."
    }

    Rectangle {
        // Shown at once on a kept still, before the printer has answered; the print's own picture only without a camera
        // (not named camera: the process' id would win over it in the bindings here, and the ground was always black)
        readonly property bool filmed: m.shot !== "" || (m.busy && !m.noCamera)
        visible: m.busy ? filmed || picture.source.toString() !== "" : m.st === null && m.shot !== ""
        width: parent.width
        // The camera's own shape, so no bars beside its picture, known before the picture is read: no jump when it is
        height: filmed ? Math.min(260, Math.round(width * m.ratio)) : 170
        radius: 8
        clip: true
        color: filmed ? "black" : Theme.hover
        Image {
            id: picture
            anchors.fill: parent
            anchors.margins: parent.filmed ? 0 : 10
            source: m.shot !== "" ? m.shot : !parent.filmed && m.st ? m.fileUrl(m.st.picture) : ""
            sourceSize: Qt.size(680, 680)
            retainWhileLoading: true            // the last one stays until the next is read, without a flash between
            cache: false
            fillMode: Image.PreserveAspectFit; asynchronous: true; mipmap: true
            onStatusChanged: {
                if (status === Image.Error && m.shots === 0) m.shot = ""           // the kept still is gone
                if (status === Image.Ready && m.shots > 0 && implicitWidth > 0) m.remember(true, implicitHeight / implicitWidth)
            }
        }
        Text {
            visible: parent.filmed && m.shot === ""     // a kept still is read in a moment: no icon flashing before it
            anchors.centerIn: parent
            text: Icons.g("camera"); font.family: Icons.familyLight; font.pixelSize: 32; color: Theme.dim
        }
        Rectangle {
            visible: m.shot !== "" && picture.status === Image.Ready
            x: 8; anchors.bottom: parent.bottom; anchors.bottomMargin: 8
            width: mark.width + 14; height: 20; radius: height / 2     // a pill, as the window's (app/CameraView.qml)
            color: Qt.rgba(0, 0, 0, 0.6)
            Row {
                id: mark
                anchors.centerIn: parent
                spacing: 5
                Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 6; height: 6; radius: 3; color: m.live ? Theme.ok : Theme.dim }
                // White on its own dark ground whatever the theme: it lies on a photograph
                Text { text: m.live ? "live" : m.age; font.family: Theme.font; font.pixelSize: Theme.size.small; color: "white" }
            }
        }
    }

    Column {
        visible: m.busy
        width: parent.width
        spacing: 7
        Item {
            width: parent.width
            height: name.height
            Text {
                id: name
                width: parent.width - percent.width - 12
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: m.busy ? (m.st.name || "A print") + (m.st.copies > 1 ? " × " + m.st.copies : "") : ""
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.size.body; weight: Theme.weight.medium }
            }
            Text {
                id: percent
                anchors { right: parent.right; baseline: name.baseline }
                text: m.busy ? Math.floor(m.st.progress || 0) + " %" : ""
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.body; features: { "tnum": 1 } }
            }
        }
        Rectangle {
            width: parent.width
            height: 4; radius: 2
            color: Theme.border
            Rectangle {
                width: parent.width * Math.max(0, Math.min(1, m.busy ? (m.st.progress || 0) / 100 : 0))
                height: parent.height; radius: 2
                color: m.paused ? Theme.dim : Theme.primary
            }
        }
        Text {
            width: parent.width
            elide: Text.ElideRight
            text: !m.timed ? "Working out the time…" : m.duration(m.st.left) + " left" + (m.paused ? "" : " · ready " + m.ready(m.st.left))
            color: Theme.dim
            font { family: Theme.font; pixelSize: Theme.size.caption }
        }
    }

    Column {
        visible: m.busy
        width: parent.width
        spacing: 2
        MenuRow {
            width: parent.width
            icon: m.paused ? "play" : "pause"
            label: m.paused ? "Go on" : "Pause"
            busy: m.doing === "pause" || m.doing === "resume"
            onClicked: m.act(m.paused ? "resume" : "pause")
        }
        MenuRow {
            visible: m.watch !== null
            width: parent.width
            icon: m.watch && m.watch.on ? "eye" : "eye-off"
            label: m.watch && m.watch.on ? "Claude watches it" : "Watch it with Claude"
            detail: m.watch && m.watch.looks ? m.watch.looks + (m.watch.looks === 1 ? " look" : " looks") + ", "
                    + (m.watch.tokens >= 1000 ? (m.watch.tokens / 1000).toFixed(1) + "k" : m.watch.tokens) + " tokens" : ""
            checkIcon: m.watch && m.watch.on ? "check" : ""
            busy: m.doing === "guard"
            onClicked: m.act("guard", [m.watch.on ? "off" : "on"])
        }
        MenuRow {
            width: parent.width
            icon: "square"
            label: m.stopArmed ? "Click again to stop it for good" : "Stop…"
            danger: m.stopArmed
            busy: m.doing === "stop"
            onClicked: m.stop()
        }
    }

    MenuButton {
        gap: 4
        icon: "box"
        label: "Open Forge"
        onClicked: { Quickshell.execDetached([m.nightforge]); m.close() }
    }
}

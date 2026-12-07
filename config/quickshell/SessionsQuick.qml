import QtQuick
import Quickshell
import Quickshell.Io

// The bottom bar's quick tasks (#4491), left of Ask Claude: a small icon for each, the Lucide one of what it came
// from (#4518), else its app's (Tasks' quick.py: a notification put off with Later, a step of your own on a task), the newest first, at most `shown`, then +N. Hover
// shows its line above it, a click opens the very thing (it stays: opening alone doesn't clear it), a right click
// clears it; +N opens Tasks' Quick tasks. Read from quick.json with a watch (every change rewrites it), never by
// running the list, which reads every task. A step of a task due later stays out until its until passes, as Tasks'
// own view (QuickData.qml). Nothing without Tasks, with none, or turned off (Settings › Bottom bar).
Row {
    id: q
    required property var bar             // SessionsBar: whether it shows

    // --- Tunables ---
    readonly property int shown: 5        // icons before +N
    readonly property int iconW: 16
    readonly property int pad: 6          // each icon's side padding
    readonly property int tipLift: 6      // between the tip and the bar

    readonly property string home: Quickshell.env("HOME")
    readonly property string tasksCmd: home + "/.local/bin/tasks"
    readonly property string path: (Quickshell.env("XDG_STATE_HOME") || home + "/.local/state") + "/nightdrive/tasks/quick.json"
    property var all: []
    property string now: ""
    readonly property var rows: all.filter(r => !r.until || r.until <= now)
    readonly property int more: Math.max(0, rows.length - shown)

    spacing: 0
    // Apart from visible, which is false with the bar's window hidden: the bar shows by this (SessionsBar)
    readonly property bool shows: BottomBar.quick && rows.length > 0
    visible: shows

    // The clock for held steps: their until is "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM", local. Not only while the bar shows: a held step may be what
    // brings it
    function tick() { now = Qt.formatDateTime(new Date(), "yyyy-MM-ddTHH:mm") }
    Timer { interval: 30000; repeat: true; running: BottomBar.quick && q.all.length > 0; triggeredOnStart: true; onTriggered: q.tick() }

    FileView {
        id: file
        path: q.path; watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: { try { const d = JSON.parse(text()); q.all = Array.isArray(d.rows) ? d.rows : [] } catch (e) {} }
        onLoadFailed: { q.all = []; if (!folder.made) folder.running = true }
    }
    // A file made later is noticed only when its folder was there to watch: before Tasks' first write it isn't, and the
    // first quick task stayed out until a restart (#4515). So the folder is made, once, and reload() watches it
    Process {
        id: folder
        property bool made: false
        command: ["mkdir", "-p", q.path.slice(0, q.path.lastIndexOf("/"))]
        onExited: { made = true; file.reload() }
    }

    function open(r) { Quickshell.execDetached([tasksCmd, "quick", "open", r.id]) }
    function clear(r) {
        all = all.filter(x => x.id !== r.id)        // gone at once; the file's next read says the same
        Quickshell.execDetached([tasksCmd, "quick", "done", r.id])
    }
    function source(r) {
        return r.kind === "step" && r.task ? "#" + r.task.number + "  " + r.task.title
             : [r.app ? r.app.name : "", (r.body || "").split("\n")[0]].filter(x => x).join("  ·  ")
    }

    Repeater {
        model: q.rows.slice(0, q.shown)
        delegate: Rectangle {
            id: cell
            required property var modelData
            readonly property string icon: modelData.app ? (modelData.app.icon || modelData.app.entry || "") : ""
            readonly property string glyph: Icons.map[modelData.icon] !== undefined ? modelData.icon : ""
            width: q.pad + q.iconW + q.pad
            height: q.height
            radius: 6
            color: area.containsMouse ? Theme.hover : "transparent"
            AppIcon {
                id: img
                anchors.centerIn: parent
                width: q.iconW; height: q.iconW
                sourceSize.width: 2 * q.iconW; sourceSize.height: 2 * q.iconW
                name: cell.glyph ? "" : cell.icon
                visible: status === Image.Ready
            }
            // Its Lucide icon; with neither that nor an app's: a step's checklist, another's bell, in the bar's quiet colour
            Text {
                visible: !img.visible
                anchors.centerIn: parent
                text: Icons.g(cell.glyph || (cell.modelData.kind === "step" ? "list-checks" : "bell"))
                color: area.containsMouse ? Theme.text : Theme.dim
                font { family: Icons.family; pixelSize: q.iconW }
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                cursorShape: Qt.PointingHandCursor
                onClicked: e => e.button === Qt.RightButton ? q.clear(cell.modelData) : q.open(cell.modelData)
            }
            PopupWindow {
                visible: area.containsMouse && q.bar.visible
                anchor.item: cell
                anchor.rect.x: cell.width / 2 - width / 2
                anchor.rect.y: -height - q.tipLift
                implicitWidth: Math.min(420, tip.implicitWidth + 24)
                implicitHeight: tip.implicitHeight + 16
                color: "transparent"
                Rectangle {
                    anchors.fill: parent
                    radius: 6
                    color: Qt.rgba(Theme.launcherBg.r, Theme.launcherBg.g, Theme.launcherBg.b, 1)
                    Column {
                        id: tip
                        x: 12; y: 8
                        width: Math.min(396, Math.max(title.implicitWidth, sub.implicitWidth))
                        spacing: 2
                        Text {
                            id: title
                            width: parent.width
                            text: cell.modelData.title
                            elide: Text.ElideRight
                            color: Theme.text
                            font { family: Theme.font; pixelSize: Theme.size.small; weight: Theme.weight.medium }
                        }
                        Text {
                            id: sub
                            width: parent.width
                            text: q.source(cell.modelData) + "   ·   right click clears"
                            elide: Text.ElideRight
                            color: Theme.dim
                            font { family: Theme.font; pixelSize: Theme.size.small }
                        }
                    }
                }
            }
        }
    }
    // +N: the rest, in Tasks' Quick tasks
    Rectangle {
        visible: q.more > 0
        width: visible ? plus.implicitWidth + 2 * q.pad : 0
        height: q.height
        radius: 6
        color: moreArea.containsMouse ? Theme.hover : "transparent"
        Text {
            id: plus
            anchors.centerIn: parent
            text: "+" + q.more
            color: moreArea.containsMouse ? Theme.text : Theme.dim
            font { family: Theme.font; pixelSize: Theme.size.small }
        }
        MouseArea {
            id: moreArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: Quickshell.execDetached([q.tasksCmd, "project", "Quick tasks"])   // the view, by its name
        }
    }
}

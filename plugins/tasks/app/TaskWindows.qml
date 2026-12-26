import QtQuick
import Quickshell
import Quickshell.Io

// The tasks' own windows (TaskWindow, #4051): open(t) makes one for a task, or brings forward the one already showing
// it. And the double click on a row that opens one: its first click has opened the task's page by then, so the second
// lands on the page, not the row. For the double-click interval a small catcher lies where the first press was;
// pressed, the page closes again and the task opens in its own window. A click anywhere else goes to the page as ever.
// Over the main window's keyRoot (shell.qml), which tells it every press (pressed) and each row opened by a click (arm).
Item {
    id: root
    required property var app           // shell.qml's window
    required property var shell         // the ShellRoot: a window is its child, not the main window's
    property var windows: []
    readonly property int count: windows.length     // while any is open, the main window reads on even hidden

    function open(t) {
        if (!t) return
        const was = windows.find(w => w.openId === t.id)
        if (was) { raise(was.title); return }
        if (!maker) maker = Qt.createComponent("TaskWindow.qml")
        // Given as it opens (createObject): bound in the component, they came out undefined in the window (Mail's MessageWindow)
        const w = maker.createObject(shell, { main: app, openId: t.id })
        windows = windows.concat([w])
        w.ending.connect(() => { closing = closing.concat([w]); windows = windows.filter(x => x !== w) })
        w.left.connect(() => closing = closing.filter(x => x !== w))
        w.fronted.connect(() => root.fronted(w.openId))
    }
    // What each window shows and has written, for ViewKeep to keep over a reload, which closes them (#4176)
    readonly property var kept: windows.map(w => w.kept)
    property var closing: []                // closed, their commands still running: what they have unsent is theirs still
    readonly property var unsaved: windows.concat(closing).map(w => w.unsaved).filter(u => u)      // and what of it is only there (#5048)
    signal fronted(string id)               // one of them came to the front: its task's id
    // After a reload: the windows open again, each on its task with what was written there (ViewKeep)
    function reopen(list) {
        for (const k of list || []) {
            const t = app.tasks.find(x => x.id === k.id)
            if (!t || windows.some(w => w.openId === t.id)) continue
            open(t)
            windows[windows.length - 1].resume(k)
        }
    }
    // The main window to the front again, when it was there before a reload that opened these after it: the newest
    // window takes Hyprland's focus. Found by Tasks' own pid, so another Tasks (a test's) is left alone
    function raiseMain() {
        if (Quickshell.env("NIGHTDRIVE_TESTWIN")) return      // a test's, on a screen out of sight: never the user's keys
        Quickshell.execDetached(["sh", "-c",
            'a=$(hyprctl -j clients | jq -r --arg t "$1" --argjson p "$2" \'[.[] | select(.pid == $p and .title == $t)] | first | .address // empty\'); '
            + '[ -n "$a" ] && hyprctl dispatch "hl.dsp.focus({ window = \\"address:$a\\" })"', "sh", app.title, String(pid.value)])
    }
    // Quickshell's pid: the shell a Process starts is its child
    Process {
        id: pid
        property int value: 0
        running: true
        command: ["sh", "-c", "echo $PPID"]
        stdout: StdioCollector { onStreamFinished: pid.value = parseInt(text) || 0 }
    }
    // Hyprland's focus on it, found by its title among Quickshell's windows (kit/app.sh's app_raise)
    function raise(title) {
        Quickshell.execDetached(["sh", "-c",
            'a=$(hyprctl -j clients | jq -r --arg t "$1" \'[.[] | select(.class == "org.quickshell" and .title == $t)] | first | .address // empty\'); '
            + '[ -n "$a" ] && hyprctl dispatch "hl.dsp.focus({ window = \\"address:$a\\" })"', "sh", title])
    }
    // By its file, so it isn't compiled before one is opened (#6050)
    property Component maker: null

    property point pressAt
    function pressed(p) { pressAt = p }
    function arm(t) {
        catcher.task = t
        catcher.x = pressAt.x - catcher.width / 2
        catcher.y = pressAt.y - catcher.height / 2
        disarm.restart()
    }
    MouseArea {
        id: catcher
        property var task: null
        visible: task !== null
        width: 24; height: 24                   // a touchpad's second tap lands a few pixels off the first
        onPressed: {
            const t = task
            task = null
            root.app.openId = ""
            root.open(t)
        }
    }
    Timer { id: disarm; interval: Qt.styleHints.mouseDoubleClickInterval; onTriggered: catcher.task = null }
}

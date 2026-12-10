pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Ask Claude's own settings (launcher › Settings › Ask Claude, AskClaudeSettingsLevels.qml): which parts of a new
// conversation's start (AskClaudeStart.qml, #4945) show above the field: Try (suggestions) and Recent (your last
// requests), and whether the bottom bar's button has its name after the bubble (label, SessionsAsk.qml). All on until
// turned off: only the file's "hidden" list hides one, as the bottom bar's parts (BottomBar.qml).
Singleton {
    id: ap
    readonly property string file: Quickshell.env("HOME") + "/.local/state/nightdrive/ask-claude.json"   // { "hidden": ["try"] }

    property var hidden: []                // the parts turned off: try, recent, label
    function shown(part) { return hidden.indexOf(part) < 0 }
    readonly property bool showTry: shown("try")
    readonly property bool showRecent: shown("recent")
    readonly property bool showLabel: shown("label")

    // Shown at once, then saved atomically and in-process (the file's watch brings the same back), as BottomBar's
    function setShown(part, v) {
        hidden = hidden.filter(n => n !== part).concat(v ? [] : [part])
        view.setText(JSON.stringify({ hidden: hidden }) + "\n")
    }

    FileView {
        id: view
        atomicWrites: true
        path: ap.file; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            let v = null
            try { v = JSON.parse(text()) } catch (e) {}
            const n = v && Array.isArray(v.hidden) ? v.hidden : []
            if (JSON.stringify(n) !== JSON.stringify(ap.hidden)) ap.hidden = n
        }
        onLoadFailed: ap.hidden = []
    }
}

pragma Singleton
import QtQuick
import Quickshell
import qs.prefs

// The bottom bar's settings for the bar itself (SessionsBar.qml draws it) and the launcher's Settings › Bottom bar
// (BottomBarLevels.qml): what they are, and their files, is prefs/BottomBarPrefs.qml, which Settings' window reads too.
// A part whose program isn't here (Claude Code, the Tasks plugin) doesn't show, whatever its switch says; `missing` says
// why, for its row. With no part to show there is no bar: it would be an empty strip taking room from the windows.
// Its names before 0.7, the sessions bar, live on in the files: SessionsBar.qml and its parts, claude-sessions-bar, the
// IPC target sessionsbar, and older comments.
Singleton {
    readonly property alias prefs: prefs
    readonly property alias on: prefs.on
    readonly property bool sessions: prefs.shows("sessions")     // the chips, and the + after them:
    readonly property bool newButton: prefs.shows("new")         // off alone, it takes no room (#6358)
    readonly property bool quick: prefs.shows("quick")           // SessionsQuick shows with a quick task only
    readonly property bool ask: prefs.shows("ask")
    BottomBarPrefs {
        id: prefs
        claude: Claude.installed
        sessionsRun: Claude.found.length > 0
    }
}

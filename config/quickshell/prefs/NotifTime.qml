import Quickshell
import qs

// How long a notification's popup stays: the shared settings' notifications.json ({ "seconds": N }; missing = the
// default), which sync carries to the other machines. Notifs.qml shows them by it.
Scope {
    id: p
    readonly property int defaultSeconds: 5
    readonly property var choices: [2, 3, 4, 5, 7, 10, 15, 20, 30]
    readonly property real seconds: prefs.values.seconds > 0 ? prefs.values.seconds : defaultSeconds
    function set(sec) { prefs.set({ seconds: sec }) }
    NdSettings { id: prefs; area: "notifications" }
}

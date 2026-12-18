import QtQuick
import Quickshell

// A Wi-Fi chip whose firmware stopped answering (hypr/scripts/wifi-reset, #5472): `stuck`, and reset(), which the
// Wi-Fi menu and Settings › Wi-Fi offer as Reset Wi-Fi. Turning Wi-Fi off and on only soft-blocks the radio and leaves
// the firmware as it was. Read every 10 s while `watching` (theirs: Wi-Fi on and not connected, as a connected chip
// answers); a Scope, so it takes no room in the menu's Column.
Scope {
    id: w
    property bool watching: false
    property bool stuck: false
    readonly property bool resetting: resetProc.running
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/wifi-reset"

    onWatchingChanged: if (!watching) stuck = false
    Timer { interval: 10000; repeat: true; running: w.watching; triggeredOnStart: true; onTriggered: checkProc.reread() }
    Sh {
        id: checkProc
        command: [w.script, "check"]
        onResult: text => { try { w.stuck = w.watching && JSON.parse(text).stuck === true } catch (e) {} }
    }

    // In a session of its own (setsid -w): a menu closed meanwhile ends its process, which would leave the reset
    // halfway, the device unbound. The script asks for the password (pkexec) and says how it went in a notification.
    function reset() { if (!resetProc.running) resetProc.running = true }
    Sh {
        id: resetProc
        command: ["setsid", "-w", w.script, "reset", "--notify"]
        onResult: checkProc.reread()
    }
}

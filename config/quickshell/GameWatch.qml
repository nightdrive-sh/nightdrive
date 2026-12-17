import QtQuick
import Quickshell
import Quickshell.Io

// Game Mode while playing (#4589): when a game starts or ends (the signal bus's game.running), hypr/scripts/game-mode
// follow turns it on or off, if that is the choice (Settings › Game Mode, the switch in Games). The script reads what
// runs now itself, so this only says when to look: at each change, and once the bus is there, for what changed while
// the shell was away. A change of the profile too (gamemode), as the script then tells the bus what the choice is now.
// One at a time, as a rule may hold one for a minute; a change meanwhile looks once more after it.
Scope {
    id: w
    property bool again: false
    function look() { if (proc.running) again = true; else proc.running = true }

    SignalSocket {
        patterns: ["game.running", "gamemode"]
        onReady: w.look()
        onMessage: msg => { if (msg.t === "game.running" || msg.t === "gamemode") w.look() }
    }
    Process {
        id: proc
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/game-mode", "follow"]
        onExited: if (w.again) { w.again = false; Qt.callLater(w.look) }
    }
}

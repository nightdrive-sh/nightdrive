import QtQuick
import Quickshell
import Quickshell.Io

// A stream to the signal bus (config/signals/broker.py, docs/signals.md): watches `patterns` and passes each line on as
// message(msg), the bus's own answers ({ok, …}) among them. `shows` tells the bus which cards this client puts on
// screen ("hold": a request a rule holds waits only while such a client is connected, holds.py). Without the bus it
// tries again every RETRY ms, and says ready() each time it is through, so a card can ask what it missed.
// watching: false only sends (Notifs.qml's notification.received): no watch, so the bus sends it nothing back.
// Talks to the socket itself: no process is started for a signal (the bus's budget, Dashboard #3747 › Väylä).
Socket {
    id: sock
    property var patterns: ["*"]
    property var shows: []
    property bool watching: true
    signal message(var msg)
    signal ready()

    path: Quickshell.env("XDG_RUNTIME_DIR") + "/nightdrive/signals.sock"
    connected: true

    function send(obj) {
        if (!connected) return false
        write(JSON.stringify(obj) + "\n")
        flush()
        return true
    }

    onConnectedChanged: {
        if (!connected) return
        if (sock.watching) send({ op: "watch", patterns: sock.patterns, shows: sock.shows })
        sock.ready()
    }

    parser: SplitParser {
        onRead: line => {
            let msg = null
            try { msg = JSON.parse(line) } catch (e) { return }
            sock.message(msg)
        }
    }

    // The bus not running yet (it starts with the session, as this does) or restarted: connect again
    property Timer retry: Timer {
        interval: 3000
        repeat: true
        running: !sock.connected
        onTriggered: sock.connected = true
    }
}

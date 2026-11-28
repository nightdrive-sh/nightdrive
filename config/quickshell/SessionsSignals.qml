import QtQuick
import Quickshell
import "SessionsSignals.js" as Sig

// The Claude Code sessions' signals (#3757): what the sessions bar sees change (Claude.seen) goes to the signal bus as
// session.started / waiting / done / ended and the state session.status, decided in SessionsSignals.js. Sent whether
// the bar shows or not, and for the session whose window you're in too: a rule may want it ("alarm me when #3747's
// session is done"). With no bus running, nothing (-q): the bar and claude-notify carry the news as before.
QtObject {
    id: sig
    required property var claude
    property var was: null      // SessionsSignals.step's state; null until the first look

    function look() {
        if (!claude.scanned) return   // before the first scan every session would be new
        const r = Sig.step(was, claude.seen, Math.floor(Date.now() / 1000))
        was = r.next
        for (const [topic, data, key, kind] of r.out)
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/signals", "emit", topic,
                                     "--json", JSON.stringify(data), "--key", String(key).slice(0, 128),
                                     "--src", "sessions", "-q"].concat(kind === "state" ? ["--state"] : []))
    }

    property Connections watch: Connections {
        target: sig.claude
        function onSeenChanged() { sig.look() }
    }
    // A closed session ends only once it has stayed missing a while (Sig.GONE_AFTER): look again though nothing changes
    property Timer again: Timer { interval: 5000; repeat: true; running: true; onTriggered: sig.look() }
}

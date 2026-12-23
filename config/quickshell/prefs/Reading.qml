import QtQuick
import qs

// A setting's reading (Sh) beside its writing, which is a program of its own: a read under way as a value changes, or asked
// for before that is written, would answer with the old one and put it back on the screen. changed() drops such an answer
// and reads once the write has had its time; without a read in that while there is none, as what shows is right already.
Sh {
    id: r
    signal found(string text)
    property bool dropping: false
    property bool missed: false             // an answer was dropped, or a read is wanted
    function read() { if (dropping) missed = true; else reread() }
    // Again and again while it shows: one that takes longer than the time between isn't started over
    function poll() { if (!running) read() }
    function changed() {
        if (running) missed = true
        dropping = true
        settle.restart()
    }
    onResult: text => { if (dropping) missed = true; else found(text) }
    property Timer settle: Timer {
        interval: 1000
        onTriggered: {
            r.dropping = false
            if (r.missed) { r.missed = false; r.reread() }
        }
    }
}

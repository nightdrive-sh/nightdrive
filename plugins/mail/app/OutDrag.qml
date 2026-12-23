import QtQuick
import qs
import qs.kit
import "refs.js" as Refs

// Threads and messages dragged out of Mail (the kit's AppDragOut), as text/plain: a line each (refs.js) saying what the
// mail is and how Claude reads it, for a Claude Code terminal (#3611); any app that takes text gets the same line. Only
// text: a terminal given a text/uri-list too pastes that instead (kitty does), and a file of the message would let
// Claude read past Access. The list's threads go once the pointer leaves the window (Actions.qml), as inside it they
// drag to a folder; a message goes from its header in the reading pane or a message window (Thread.qml).
AppDragOut {
    function day(ts) { return ts ? Regional.format(new Date(ts * 1000), "short") : "" }

    // What follows the pointer: the subject, or how many threads
    function prepare(label, many) { picture(many ? "mails" : "mail", label || "(no subject)") }
    // The list's threads (notmuch search's rows)
    function threads(item, ts) { start(item, Refs.text(ts.map(t => Refs.thread(t, day(t.timestamp))))) }
    // One message of an open thread; who: the sender's name
    function message(item, m, who) { start(item, Refs.text([Refs.message(m, who, day(m.timestamp))])) }
    function start(item, text) { if (text) carry(item, { "text/plain": text }) }
}

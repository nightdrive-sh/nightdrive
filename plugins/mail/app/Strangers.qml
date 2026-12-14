import QtQuick
import qs
import "addresses.js" as Addresses

// The receivers of a reply of Claude's to look at twice (lib/chat_offer.py's outside, #5133): those it added, and a Reply-To
// of an address the thread doesn't have, as long as they are still in To, Cc or Bcc: a mail may be behind them. Shown under the fields, and Send asks once more
// (ask): its first press says who, the next one sends. Another one among them asks again.
Text {
    id: root
    required property QtObject c
    property var outside: []            // addresses
    property string receivers: ""       // To, Cc and Bcc as they are now
    readonly property var still: {
        const there = Addresses.split(receivers).map(p => p.address.toLowerCase())
        return outside.filter(a => there.indexOf(a.toLowerCase()) >= 0)
    }
    // A draft's are asked for as it opens (Writing.markOutside): nothing is sent before they are known, and if they can't be,
    // the first press says so
    property bool checking: false
    property bool unknown: false
    property string agreed: ""          // what Send was pressed for once
    onOutsideChanged: agreed = ""
    function start() { outside = []; checking = false; unknown = false; agreed = "" }
    // What to say instead of sending, "" to send
    function ask() {
        if (checking) return "Not sent yet: looking up whether Claude added receivers. Send again in a moment"
        const now = unknown ? "?" : still.join(", ")
        if (now === "" || agreed === now) return ""
        agreed = now
        return unknown ? "Not sent yet. Couldn't look up whether Claude added receivers: check them, then send again (Ctrl+Enter)"
                       : "Not sent yet. Check " + now + ": " + why + ". Send again (Ctrl+Enter) if that is right"
    }
    readonly property string why: "Claude added it, or the mail asks for the answer there"
    visible: still.length > 0
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    text: "Check " + still.join(", ") + ": " + why
    color: c.warning; font.family: c.font; font.pixelSize: Theme.size.small
}

import QtQuick
import qs
import "addresses.js" as Addresses

// The receivers of a reply that Claude added and no message of the thread is from or to (lib/chat_offer.py, #5133), as long as
// they are still in To, Cc or Bcc: a mail may have talked it into them. Shown under the fields, and Send asks once more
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
    property string agreed: ""          // those Send was pressed for once
    onOutsideChanged: agreed = ""
    // What to say instead of sending, "" to send
    function ask() {
        const now = still.join(", ")
        if (now === "" || agreed === now) return ""
        agreed = now
        return "Not sent yet. " + now + (still.length === 1 ? " isn't" : " aren't") + " in this thread: Claude added "
               + (still.length === 1 ? "it" : "them") + ". Send again (Ctrl+Enter) if that is right"
    }
    visible: still.length > 0
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    text: "Not in this thread, added by Claude: " + still.join(", ")
    color: c.warning; font.family: c.font; font.pixelSize: Theme.size.small
}

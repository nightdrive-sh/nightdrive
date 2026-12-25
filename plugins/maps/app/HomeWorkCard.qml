import QtQuick
import qs
import qs.kit

// Where is home, and where is work: one question at a time, on a card over the map that is in nobody's way: anything else on the
// map (a place's card, a route) comes instead of it, and it is there again after. Asked by itself once (Prefs.homeAsked), and
// then from the sidebar's rows, Settings (⌘,) and `maps address`. The answers are the user's Places (lib/homework.py).
AppFloatCard {
    id: root
    required property QtObject lookup
    required property QtObject favourites
    property var view: null
    property bool free: true            // nothing else is on the map now
    property real room: 500
    property alias finder: finder
    property var queue: []               // "home", "work": those still to be asked, the first of them now
    property bool first: false          // the first time's: over once they are gone through
    property int count: 0               // of how many
    readonly property string which: queue[0] || ""
    readonly property bool asking: which !== ""
    readonly property var now: asking ? favourites.usual(which) : null
    readonly property string name: which === "work" ? "Work" : "Home"
    readonly property bool due: favourites.loaded && Prefs.known && !Prefs.homeAsked && !asking
    onDueChanged: if (due) Qt.callLater(begin, "")
    Component.onCompleted: if (due) Qt.callLater(begin, "")

    signal given(string which, var place, bool move)
    signal removed(string which)
    signal closed()                     // the keys were here

    // one: "home" or "work"; "" the first time, for those that have no address
    function begin(one) {
        if (!one && !due) return
        // One picked while the first time isn't over: the other's turn still comes
        first = Prefs.known && favourites.loaded && !Prefs.homeAsked
        const missing = first ? ["home", "work"].filter(w => w !== one && !favourites.usual(w)) : []
        queue = (one ? [one] : []).concat(missing)
        count = queue.length
        if (!count) { Prefs.setHomeAsked(); return }
        finder.field.text = ""
        take()
    }
    function take() { if (visible) finder.field.forceActiveFocus() }
    function next() {
        queue = queue.slice(1)
        finder.field.text = ""
        if (asking) { take(); return }
        if (first) Prefs.setHomeAsked()
        closed()
    }
    function skip() { if (finder.field.text) finder.field.text = ""; else next() }

    visible: asking && free
    onVisibleChanged: if (!visible && asking) closed()      // a field out of sight would keep the keys
    height: body.height + 32
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }

    component Line: Text {
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small
    }
    Column {
        id: body
        x: 18; y: 16
        width: parent.width - 36
        spacing: 12
        Item {
            width: parent.width; height: title.height
            Text {
                id: title
                textFormat: Text.PlainText
                text: root.which === "work" ? "Where is work?" : "Where is home?"
                color: root.c.title; font.family: root.c.font; font.pixelSize: Theme.size.heading; font.weight: Theme.weight.demibold
            }
            Text {
                visible: root.count > 1
                anchors { right: parent.right; baseline: title.baseline }
                textFormat: Text.PlainText
                text: (root.count - root.queue.length + 1) + " of " + root.count
                color: root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
            }
        }
        Line {
            color: root.c.text; font.pixelSize: Theme.size.body
            text: !root.now ? root.name + " is then first in the sidebar, and found by its name in the search and for a route."
                : "Now " + (root.now.brief || root.now.lat.toFixed(5) + ", " + root.now.lng.toFixed(5)) + ". The address you pick takes its place."
        }
        Rectangle {
            width: parent.width; height: finder.height
            radius: 8
            color: root.c.hover
            border.color: finder.field.activeFocus ? root.c.primary : root.c.line
            PlaceFinder {
                id: finder
                c: root.c; lookup: root.lookup; favourites: root.favourites
                view: root.view
                width: parent.width
                room: Math.max(150, root.room - 210)
                hint: "Its address"
                onPicked: place => { const w = root.which, move = !!root.now; root.next(); root.given(w, place, move) }
                Connections { target: finder.field; function onEscapePressed() { root.skip() } }
            }
        }
        // What a new circle sets off (config/hypr/scripts/place_phone.py): nothing now, the phone's next coming and going
        Line { text: "Kept in your Places: reminders and schedules use it, and Companion on your phone tells when you come and go." }
        Row {
            spacing: 8
            AppButton { c: root.c; glyph: root.now ? "x" : "skip-forward"; label: root.now ? "Cancel" : "Skip"; cap: "Esc"; onClicked: root.next() }
            AppButton { visible: !!root.now; c: root.c; glyph: "trash-2"; label: "Remove the address"; onClicked: { const w = root.which; root.next(); root.removed(w) } }
        }
    }
}

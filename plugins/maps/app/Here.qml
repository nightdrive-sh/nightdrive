import QtQuick
import qs.kit

// Where this computer is (lib/here.py), read once for each press of its button: known by a Place's Wi-Fi, or looked up with
// GeoClue once the user has said yes to it. `spot` is what the map shows, `words` what is said of it on a card (HereCard):
// that it is only rough, or not known. Neither is kept, and both go by themselves after a while, as the computer moves.
Item {
    id: root
    required property QtObject lookup
    readonly property int stays: 10 * 60000      // ms

    property var spot: null             // { lng, lat, accuracy (m), place (the Place's name or ""), rough }
    property string words: ""
    property bool off: false            // the user has said no to looking it up: the words' button leads to the settings
    readonly property bool busy: asker.busy
    property string service: ""         // whose service would be asked: not "" while the user is being asked
    property bool modem: false          // the mobile cell would go there too
    property var then: null             // who wants it: a route's end, or null for the map alone
    property real readAt: 0

    signal found(var spot)              // to be gone to

    function find(next) { clear(); then = next || null; ask([]) }
    function ask(more) {
        asker.ask(["where", "--json", "--window"].concat(more), (d, error) => {
            readAt = Date.now()
            if (d && d.need === "ask") { modem = d.modem; service = d.service; return }     // then waits for the answer
            const next = then
            then = null
            if (!d) { words = error; return }
            if (d.need) { off = true; words = "This Wi-Fi isn't one of your Places with an address, and looking up where you are is off."; return }
            spot = d
            if (d.rough) words = "Only roughly known: somewhere in the circle, within " + about(d.accuracy) + "."
            else if (next) { next({ id: "", now: true, name: "Current location", kind: "", glyph: "locate-fixed", brief: "", address: [], lat: d.lat, lng: d.lng, zoom: 16 }); return }
            found(d)
        })
    }
    // The question's answer: said with the lookup, as the settings' file isn't written yet
    function answer(yes) {
        const next = then           // the question's closing may clear it
        clear()
        then = next
        Prefs.setLocate(yes)
        ask(["--lookup=" + (yes ? "yes" : "no")])
    }
    function about(metres) {
        return Prefs.imperial ? Math.ceil(metres / 1609.344) + " miles" : Math.ceil(metres / 1000) + " km"
    }
    function clear() { asker.drop(); spot = null; words = ""; off = false; service = ""; then = null }
    readonly property bool shown: !!spot || words !== "" || busy

    // By the clock, as a long timer stands still while the computer sleeps
    Timer { interval: 30000; repeat: true; running: !!root.spot || root.words !== ""; onTriggered: if (Date.now() - root.readAt > root.stays) root.clear() }
    // Refused in Claude's shell, which the window may have been started from; what it finds stays in the window
    Ask { id: asker; command: root.lookup.command; environment: ({ CLAUDECODE: null, NIGHTDRIVE_MCP: null }) }
}

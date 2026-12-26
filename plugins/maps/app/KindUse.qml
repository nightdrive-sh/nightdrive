import QtQuick
import Quickshell
import Quickshell.Io
import "ServiceKinds.js" as K

// How often each kind of service has been picked from the search, for the order of its buttons (KindChips). This computer's
// own, as Recents are
Item {
    id: root
    property var used: ({})
    function count(kind) { used = K.picked(used, kind.id); file.setText(JSON.stringify(used)) }
    function order(kinds) { return K.order(kinds.map(k => k.id), used, Prefs.car !== null).map(id => kinds.find(k => k.id === id)) }
    FileView {
        id: file
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/maps/kinds.json"
        blockLoading: true
        printErrors: false              // none before the first
        onLoaded: {
            try { root.used = K.picked(JSON.parse(text())) }
            catch (e) { console.warn("Maps: kinds.json can't be read: " + e) }
        }
    }
}

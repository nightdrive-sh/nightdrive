import QtQuick
import Quickshell

// Quickshell's own notices about itself. A reload on save and `nightdrive restart` say nothing: the bar redrawing is
// enough, and a popup each time was noise (#5062). Two things still get one:
// - NIGHTDRIVE_QS_CRASHED: hypr/scripts/desktop-shell started this qs after a crash, and this is its one notice of it
//   (it can't notify while qs, the service, is down), with its sound. Once per process: the flag stays in qs's
//   environment, so a later reload on save would say it again; the PersistentProperties survives the reload.
// - A reload that failed, with the first line of its error.
Scope {   // not an Item: inside one the PersistentProperties starts afresh on each reload
    // Detached, as a Process would die with its component in a reload during the sleep, which gives a restarted qs
    // time to own the notification service again. In onLoaded: on a reload `crash` is the old one only from there.
    PersistentProperties {
        id: told
        reloadableId: "shellNotices"
        property bool crash: false
        onLoaded: {
            if (!Quickshell.env("NIGHTDRIVE_QS_CRASHED") || crash) return
            crash = true
            Quickshell.execDetached(["bash", "-c", "sleep 1; notify-send -e -a Quickshell 'The top bar crashed and started again'"])
        }
    }
    Connections {
        target: Quickshell
        function onReloadFailed(error) {
            Quickshell.execDetached(["notify-send", "-e", "-a", "Quickshell", "The top bar didn't reload", error.split("\n")[0]])
        }
    }
}

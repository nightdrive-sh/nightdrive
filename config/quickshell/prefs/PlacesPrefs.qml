import QtQuick
import Quickshell
import qs

// Locations (places in the code): names for Wi-Fi networks (work = "OfficeWiFi"), which Remind and Schedule can wait for arriving at or leaving.
// hypr/scripts/places does the work (its file ~/.config/nightdrive/places.json); this keeps no copy of its rules
Scope {
    id: p
    property bool active: false     // reads again and again: another network may be joined meanwhile
    property var places: []         // places list --json: [{ name, wifi: [SSIDs], here, phone, centre: { lat, lon, radius, address? } | null, circle: a phone watches that itself }]
    property var wifi: []           // the SSIDs now (usually one)
    property var notice: null       // what this computer notices: { place, phone, here }, or null (hypr/scripts/place_near_watch.py)
    property var phones: []         // the user's phones it could notice, by their Tailscale names
    property bool loaded: false     // read once: until then "…" rather than "no places"
    property bool busy: false       // from a change until the list is read again
    property bool written: false    // … and only the reading after it ends that
    signal failed(string why)
    readonly property string ssid: wifi.length ? wifi[0] : ""
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/places"

    function find(name) { return places.find(x => x.name.toLowerCase() === name.toLowerCase()) || null }
    function nets(place) {
        const all = place.wifi.concat(place.centre ? ["phone within " + place.centre.radius + " m"] : [])
        return all.length ? all.join(", ") : "no networks"
    }
    function read() { reader.reread() }
    function add(name, ssid) { change(["add", name, ssid]) }
    function forget(name, ssid) { change(["forget", name, ssid]) }
    function remove(name) { change(["remove", name]) }
    function offMap(name) { change(["centre", name, "none"]) }
    function noticePhone(name, phone) { change(phone ? ["notice", name, phone] : ["notice-off"]) }
    function change(args) {
        busy = true
        writer.write([script].concat(args, ["--json"]))
    }
    Timer { interval: 5000; repeat: true; running: p.active; triggeredOnStart: true; onTriggered: if (!reader.running) p.read() }
    Writes {
        id: writer
        name: "places"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "The change failed")
            if (writer.busy) return
            p.written = true
            p.read()
        }
    }
    Sh {
        id: reader
        command: [p.script, "list", "--json", "--phones"]
        onResult: text => {
            try { const d = JSON.parse(text); p.places = d.places || []; p.wifi = d.wifi || []; p.notice = d.notice || null; p.phones = d.phones || [] }
            catch (e) { p.places = []; p.wifi = [] }
            p.loaded = true
            if (p.written && !writer.busy) { p.written = false; p.busy = false }
        }
    }
}

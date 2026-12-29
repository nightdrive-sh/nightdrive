import QtQuick
import qs
import qs.kit

// Photos' settings (⌘,, the gear by the sidebar's title, `photos settings`): Overview, how all of it stands; new photos from iCloud; Photos
// Cloud, set up here (CloudPlace), as it is (CloudSettings) or as this computer only looks at it (CloudReading); and how much of the
// library this computer keeps (CloudRoom). A page's keys work on that page only
SettingsFrame {
    id: root
    required property var cloud             // Cloud.qml
    required property var icloud            // ICloud.qml
    required property int count             // the timeline's photos
    signal closed()
    signal boxAsked()
    signal detailsAsked()
    signal leavingAsked()
    signal signInAsked()
    signal signOutAsked()
    visible: false
    page: "overview"
    pages: [{ id: "overview", name: "Overview", glyph: "layout-grid" },
            { id: "icloud", name: "From iCloud", short: "iCloud", glyph: "cloud-download", tone: icloud.state && !cloud.reads ? icloud.state.tone : "" },
            { id: "cloud", name: "Photos Cloud", short: "Cloud", glyph: "cloud", tone: cloud.state ? cloud.state.tone : "" },
            { id: "room", name: "On This Computer", short: "Here", glyph: "hard-drive" }]
    readonly property Item shown: ({ overview: overview, icloud: apple, room: room })[page] || (!cloud.on ? place : cloud.reads ? reading : uploads)
    function open(at) {
        cloud.refresh(); icloud.refresh()
        apple.show(); room.show()
        if (!cloud.on) place.look()
        page = at || "overview"
        visible = true
        forceActiveFocus()
    }
    function to(name) { if (name !== "room") room.show(); page = name; forceActiveFocus() }
    // A count of what would come is of no use without its answer in sight
    function close() { visible = false; icloud.forget(); apple.show(); room.show(); closed() }
    onPicked: name => to(name)
    onCloseAsked: close()
    // When, in a sentence: "today at 14:32", "27 Dec 2026 at 9:05"
    function day(seconds) {
        if (!seconds) return "never"
        const d = new Date(seconds * 1000), two = n => String(n).padStart(2, "0"), iso = Regional.iso(d)
        return (iso === Regional.iso(new Date()) ? "today" : Regional.format(iso, "medium")) + " at " + Regional.time(two(d.getHours()) + ":" + two(d.getMinutes()))
    }
    Keys.onPressed: e => {
        const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        if (cmd && e.key === Qt.Key_Comma) close()
        else if (cmd || e.isAutoRepeat) return
        // The page first: ⏎ and Esc answer its question while it asks one
        else if (shown.key(e)) {}
        else if (e.key === Qt.Key_Escape) close()
        else if (e.key === Qt.Key_Left || e.key === Qt.Key_Up) step(-1)
        else if (e.key === Qt.Key_Right || e.key === Qt.Key_Down) step(1)
        else return
        e.accepted = true
    }

    SettingsOverview {
        id: overview
        visible: root.shown === this
        width: parent.width
        c: root.c; cloud: root.cloud; icloud: root.icloud; count: root.count; day: root.day
        onPicked: page => root.to(page)
        onDetailsAsked: root.detailsAsked()
        onSignInAsked: root.signInAsked()
    }
    ICloudSettings {
        id: apple
        visible: root.shown === this
        width: parent.width
        c: root.c; icloud: root.icloud; writer: root.cloud.writer; day: root.day
        onSignInAsked: root.signInAsked()
        onSignOutAsked: root.signOutAsked()
        onDone: root.forceActiveFocus()
    }
    CloudPlace {
        id: place
        visible: root.shown === this
        width: parent.width
        c: root.c; cloud: root.cloud
        onBoxAsked: root.boxAsked()
        onEscaped: root.forceActiveFocus()
        // Set up in it: the keys were in one of its fields
        onVisibleChanged: if (!visible && root.visible) Qt.callLater(() => { if (root.visible) root.forceActiveFocus() })
    }
    CloudSettings {
        id: uploads
        visible: root.shown === this
        width: parent.width
        c: root.c; cloud: root.cloud
        onDetailsAsked: root.detailsAsked()
    }
    CloudReading {
        id: reading
        visible: root.shown === this
        width: parent.width
        c: root.c; cloud: root.cloud
        onDetailsAsked: root.detailsAsked()
        onLeavingAsked: root.leavingAsked()
    }
    CloudRoom {
        id: room
        visible: root.shown === this
        width: parent.width
        c: root.c; cloud: root.cloud
        onPlaceAsked: root.to("cloud")
        onDone: root.forceActiveFocus()
    }
}

import QtQuick
import qs
import qs.kit
import "ICloudWords.js" as ICloudWords

// What comes from iCloud: the photos added there from a day on, or all of them. Either is looked through first, and how many that is
// and how much room they take is said before anything comes
Column {
    id: root
    required property QtObject c
    required property var icloud            // ICloud.qml
    property bool changing: false           // it has been chosen before
    signal done()                           // the keys back to the panel
    signal chosen()
    signal givenUp()
    spacing: 14
    property string wrong: ""
    property bool setting: false
    readonly property bool all: which.picked === "all"
    readonly property string since: all ? "" : from.day
    readonly property bool fits: all || from.day !== "" && from.day <= Regional.iso(new Date())
    // The answer is for what was asked: another day or choice asks anew
    readonly property var looked: icloud.looked && icloud.lookedSince === since && fits ? icloud.looked : null
    readonly property var found: looked && !looked.error ? ICloudWords.looked(looked) : null

    function show() {
        icloud.forget()
        wrong = ""
        const s = icloud.status, had = s && s.setUp
        which.picked = had && !s.since ? "all" : "new"
        from.set(had && s.since || Regional.iso(new Date()))
    }
    Component.onCompleted: from.set(Regional.iso(new Date()))
    function look() { if (!fits || icloud.looking || setting) return; wrong = ""; icloud.look(since); done() }
    function start() {
        if (!found || setting) return
        setting = true
        icloud.choose(why => { setting = false; wrong = why; if (!why) chosen() })
    }
    function key(e) {
        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (found) start(); else look() }
        else if (e.text === "a") which.picked = all ? "new" : "all"
        else if (e.text === "b" && changing) giveUp()
        else return false
        return true
    }
    function giveUp() { icloud.forget(); givenUp() }

    component Said: Text {
        width: parent.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
    }

    Row {
        spacing: 10
        AppChips {
            id: which
            c: root.c
            width: implicitWidth
            label: "What comes"
            segmented: true
            options: [{ id: "new", name: "Only new photos" }, { id: "all", name: "Everything" }]
            picked: "new"
            onAccepted: root.look()
            onEscaped: root.done()
        }
        KeyCap { anchors.bottom: parent.bottom; anchors.bottomMargin: 8; c: root.c; keys: "a" }
    }
    AppDatePicker {
        id: from
        visible: !root.all
        width: Math.min(parent.width, 280)
        c: root.c
        label: "Added to iCloud since"
        onAccepted: root.look()
        onEscaped: root.done()
    }
    Said { visible: !root.fits; color: root.c.danger; text: from.day ? "That day is yet to come." : "Write a day, or pick one." }
    Said { visible: root.all; text: "Every photo in your library and the Shared Library, at its full size. Looking through a big library takes a good while, and fetching it may take days." }
    Said { text: "Photos that are on this computer already aren’t fetched again." }

    Row {
        visible: root.icloud.looking
        spacing: 8
        Spinner { anchors.verticalCenter: parent.verticalCenter; c: root.c; running: root.icloud.looking; glyphSize: 14 }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: "Looking through iCloud…" + (root.icloud.now && root.icloud.now.done ? "  " + ICloudWords.found(root.icloud.now) : "")
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
        }
    }
    Said { visible: root.found !== null; font.pixelSize: Theme.size.body; color: root.c.text; text: root.found ? root.found.text : "" }
    AppNote {
        width: parent.width; c: root.c; closable: false
        tone: Theme.caution
        text: root.found && root.found.short ? "They don’t all fit on this disk. Fetching stops when it is full." : ""
    }
    AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.wrong || (root.looked && root.looked.error ? root.looked.error.text : "") }

    Flow {
        width: parent.width
        spacing: 8
        AppButton {
            visible: !root.icloud.looking && root.found === null
            enabled: root.fits
            c: root.c; large: true; strong: true
            glyph: "search"; label: "See What Would Come"; cap: "⏎"
            onClicked: root.look()
        }
        AppButton {
            visible: root.found !== null
            enabled: !root.setting; busy: root.setting
            c: root.c; large: true; strong: true
            glyph: root.setting ? "loader-circle" : "cloud-download"; label: "Start Fetching"; cap: "⏎"
            onClicked: root.start()
        }
        AppButton { visible: root.icloud.looking; c: root.c; large: true; label: "Stop Looking"; onClicked: root.icloud.forget() }
        AppButton { visible: root.changing; c: root.c; large: true; quiet: true; label: "Keep as It Was"; cap: "b"; onClicked: root.giveUp() }
    }
}

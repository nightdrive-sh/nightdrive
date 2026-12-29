import QtQuick
import qs
import qs.kit
import "ICloudWords.js" as ICloudWords

// Which photos are downloaded from iCloud: all, those added there since a day, or only new ones. Nothing is picked to begin with, as what is
// left out isn't seen anywhere. The first two are counted before anything comes: how many there are, and how much room they take
AppSettingsSection {
    id: root
    required property var icloud            // ICloud.qml
    property bool changing: false           // it has been chosen before
    signal done()                           // the keys back to the panel
    signal chosen()
    signal givenUp()
    title: "Which photos"
    // A hidden field keeps the keys, and its ⏎ would go on with a choice nobody sees
    onVisibleChanged: if (!visible && from.input.activeFocus) done()
    property string picked: ""              // "all", "day" or "new"
    property string wrong: ""
    property bool setting: false
    property string today: Regional.iso(new Date())     // made anew as it is used: the window may be open over midnight
    readonly property string since: picked === "all" ? "" : picked === "day" ? from.day : today
    readonly property bool fits: picked === "all" || picked === "new" || picked === "day" && from.day !== "" && from.day <= today
    // The answer is for what was asked: another day or choice asks anew
    readonly property var looked: icloud.looked && icloud.lookedSince === since && fits ? icloud.looked : null
    readonly property var found: looked && !looked.error ? ICloudWords.looked(looked) : null

    function show() {
        icloud.forget()
        wrong = ""
        today = Regional.iso(new Date())
        const s = icloud.status, had = s && s.setUp
        picked = !had ? "" : s.since ? "day" : "all"
        from.set(had && s.since || "")
    }
    function pick(name) {
        if (setting) return
        if (name !== picked) { icloud.forget(); wrong = "" }
        picked = name
        if (name === "day") { from.input.forceActiveFocus(); from.input.selectAll() } else done()
    }
    function go() {
        today = Regional.iso(new Date())
        if (!fits || icloud.looking || setting) return
        wrong = ""
        if (picked !== "new" && !found) { icloud.look(since); done(); return }
        setting = true
        icloud.choose(since, why => { setting = false; wrong = why; if (!why) chosen() })
    }
    // ⏎ goes on with the picked one only while the keys are on it: on another it picks that, and on another row it is that row's (Sign Out)
    readonly property bool going: [all, day, fresh].some(p => p.here && p.picked)
    function key(e) {
        if (going && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) go()
        else if (e.text === "a") pick({ "": "all", all: "new", new: "day", day: "all" }[picked])      // the day last: its field takes the keys
        else if (e.text === "b" && changing) giveUp()
        else return false
        return true
    }
    function giveUp() { icloud.forget(); givenUp() }

    AppSettingsPick { id: all; c: root.c; title: "All photos"; note: "Also from the Shared Library. This can take days."; picked: root.picked === "all"; onClicked: root.pick("all") }
    AppSettingsPick {
        id: day
        c: root.c; title: "Photos since a date"; note: "Photos added to iCloud on that day or later."; picked: root.picked === "day"
        onClicked: if (!picked) root.pick("day")
        AppDatePicker { id: from; width: 150; c: root.c; onAccepted: root.go(); onEscaped: root.done() }
    }
    AppSettingsPick { id: fresh; c: root.c; title: "Only new photos"; note: "Photos added to iCloud before today are not downloaded."; picked: root.picked === "new"; onClicked: root.pick("new") }

    Column {
        width: parent.width
        topPadding: 12
        spacing: 12
        AppSettingsText { visible: root.picked === "day" && from.day > root.today; c: root.c; color: root.c.danger; text: "That day is in the future." }
        AppSettingsText { visible: root.found !== null; c: root.c; font.pixelSize: Theme.size.body; color: root.c.text; text: root.found ? root.found.text : "" }
        AppNote {
            width: parent.width; c: root.c; closable: false
            tone: Theme.caution
            text: root.found && root.found.short ? "They don’t all fit on this disk. The download stops when it is full." : ""
        }
        AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.wrong || (root.looked && root.looked.error ? root.looked.error.text : "") }
        Flow {
            width: parent.width
            spacing: 8
            AppButton {
                visible: root.picked !== ""
                enabled: root.fits && !busy
                busy: root.icloud.looking || root.setting
                c: root.c; large: true; strong: true
                glyph: busy ? "loader-circle" : root.found ? "cloud-download" : ""
                label: root.icloud.looking ? "Counting Photos…" : root.picked === "new" || root.found && !root.looked.photos ? "Start" : root.found ? "Start Download" : "Count Photos"
                cap: !busy && root.going ? "⏎" : ""
                onClicked: root.go()
            }
            AppButton { visible: root.icloud.looking; c: root.c; large: true; quiet: true; label: "Stop"; onClicked: root.icloud.forget() }
            AppButton { visible: root.changing; c: root.c; large: true; quiet: true; label: "Cancel"; cap: "b"; onClicked: root.giveUp() }
            AppSettingsText { visible: root.picked === ""; c: root.c; width: implicitWidth; height: 22; verticalAlignment: Text.AlignVCenter; text: "Choose one to continue." }
            KeyCap { visible: root.picked === ""; c: root.c; keys: "a"; capSize: 18 }
        }
        AppSettingsText { visible: root.icloud.looking && text !== ""; c: root.c; text: root.icloud.now && root.icloud.now.done ? ICloudWords.found(root.icloud.now) : "" }
    }
}

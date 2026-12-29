import QtQuick
import qs
import qs.kit
import "CloudWords.js" as CloudWords
import "SettingsWords.js" as SettingsWords

// Settings' On This Computer: whether the oldest originals are only in the cloud, and how much this computer may keep. The limit is asked in
// the row as that is turned on or changed (CloudLimit), never before it can be, and nothing is on until it is answered. Where this
// computer only looks at another's library, how much room the opened photos may take
AppSettingsSection {
    id: root
    required property var cloud             // Cloud.qml
    signal placeAsked()                     // Photos Cloud's page, where it is set up
    signal done()                           // the keys back to the panel
    title: "Storage"
    readonly property var s: cloud.on && !cloud.status.error ? cloud.status : null
    readonly property bool writes: s !== null && !cloud.reads
    readonly property var room: writes ? CloudWords.room(s, cloud.now) : null
    property bool asking: false

    function show() { asking = false }
    function key(e) {
        if (asking && e.key === Qt.Key_Escape) giveUp()
        else if (e.text === "r" && room && room.can) toggle()
        else if (e.text === "l" && change.visible) ask()
        else if (e.text === "c" && check.visible) check.clicked()
        else return false
        return true
    }
    function toggle() { if (s.free) { show(); cloud.set(["free", "off"]) } else ask() }
    function ask() { question.begin(cloud.reads ? s.limit : SettingsWords.limit(s)); asking = true; question.input.forceActiveFocus(); question.input.selectAll() }
    function giveUp() { asking = false; done() }
    // More of them may stay: only the limit. Else the oldest leave now, as on the timer's runs, which wait for Wi-Fi
    function set(limit) {
        if (!asking || !s) return
        const arg = Math.max(1, Math.round(limit / 1e3)) + "KB"
        giveUp()
        if (cloud.reads || s.free && limit >= s.limit) { if (limit !== s.limit) cloud.set(["free", "--limit", arg]); return }
        cloud.set(["free", "on", "--limit", arg])
        cloud.start("upload", s.auto ? ["--auto"] : [])
    }
    // Turned off or lost meanwhile, by another program
    onWritesChanged: if (!writes && !cloud.reads) asking = false

    AppSettingsRow {
        visible: !root.cloud.on
        c: root.c
        glyph: "hard-drive"; title: "Everything is on this computer"; note: "When you have set up Photos Cloud, you can keep the oldest photos only there to free up space."
        AppButton { c: root.c; label: "Photos Cloud"; onClicked: root.placeAsked() }
    }
    AppSettingsRow {
        visible: root.cloud.on && root.s === null
        c: root.c
        glyph: "hard-drive"; title: "Free up space"; note: "You can change this when Photos Cloud works again."
    }
    AppSettingsRow {
        visible: root.writes
        c: root.c
        glyph: "hard-drive"; title: "Free up space"; note: root.room ? root.room.note : ""
        AppSettingsSwitch { visible: !!root.room && root.room.can; c: root.c; cap: "r"; on: !!root.room && root.room.on; onToggled: root.toggle() }
        AppButton { id: check; visible: !!root.room && root.room.check; enabled: !root.cloud.busy; c: root.c; label: "Check the Cloud"; cap: "c"; onClicked: root.cloud.start("verify") }
        Text { visible: !!root.room && !root.room.can && !root.room.check; textFormat: Text.PlainText; text: root.room ? root.room.value : ""; font.family: root.c.font; font.pixelSize: Theme.size.body; font.features: { "tnum": 1 }; color: root.c.dim }
    }
    AppSettingsRow {
        visible: root.writes && root.s.free || root.cloud.reads && root.s !== null
        c: root.c
        glyph: "sliders-horizontal"
        title: root.s ? "Use at most " + CloudWords.size(root.s.limit) + (root.cloud.reads ? " for opened photos" : "") : ""
        note: !root.s ? "" : root.cloud.reads ? "The ones you opened longest ago make way for new ones."
            : root.s.not_photos && root.s.not_photos.count ? "Videos and raw files (" + CloudWords.size(root.s.not_photos.bytes) + ") always stay on this computer" : "The newest photos stay on this computer"
        AppButton { id: change; visible: !root.asking; c: root.c; label: "Change"; cap: "l"; onClicked: root.ask() }
    }
    // A stop of its own, so ⏎ on another row is never its answer
    AppSettingsStop {
        visible: root.asking
        c: root.c; bleed: 0
        CloudLimit {
            id: question
            // However it went from sight, a hidden field keeps the keys, and its ⏎ would answer a question nobody sees
            onVisibleChanged: if (!visible && input.activeFocus) root.done()
            c: root.c
            s: root.writes ? root.s : null
            answers: root.cloud.reads || root.writes && root.s.free ? "Save" : "Free Up Space"
            onAnswered: limit => root.set(limit)
            onGivenUp: root.giveUp()
        }
    }
}

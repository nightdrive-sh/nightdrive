import QtQuick
import qs
import qs.kit
import "ICloudWords.js" as ICloudWords

// Settings, new photos from iCloud: signing in (ICloudSignIn), what comes (ICloudChoice, before the first fetch and when it is
// changed), whether it comes by itself, how that has gone, and the way out
Column {
    id: root
    required property QtObject c
    required property var icloud            // ICloud.qml
    property string writer: ""              // the computer that keeps this library, when this one only looks at its cloud
    signal signInAsked()
    signal signOutAsked()
    signal done()                           // the keys back to the panel
    spacing: 22
    readonly property var s: icloud.status
    readonly property var state: icloud.state
    property bool changing: false
    readonly property bool choosing: !!s && icloud.signedIn && !writer && !icloud.again && (!s.setUp || changing)
    readonly property bool set: !!s && icloud.signedIn && !writer && s.setUp && !changing
    readonly property bool fetching: icloud.now !== null && icloud.now.what !== "look"

    function show() { changing = false; choice.show() }
    function key(e) {
        for (const b of [signIn, again, fetchNow, stop, change, out])
            if (b.visible && b.enabled && e.text === b.cap) { b.clicked(); return true }
        if (e.text === "s" && set) toggle()
        else if (choosing && choice.key(e)) return true
        else return false
        return true
    }
    function toggle() { if (!icloud.busy) icloud.auto(!s.auto) }
    function day(iso) { return Regional.format(iso, "medium") }
    function when(seconds) {
        const d = new Date(seconds * 1000), two = n => String(n).padStart(2, "0")
        return Regional.format(Regional.iso(d), "medium") + ", " + Regional.time(two(d.getHours()) + ":" + two(d.getMinutes()))
    }

    component Said: Text {
        width: parent.width; wrapMode: Text.Wrap
        textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
    }

    Said {
        visible: root.writer !== ""
        font.pixelSize: Theme.size.body
        text: root.writer + " keeps this library, and this computer only looks at it. Turn on photos from iCloud there."
    }

    // Before signing in ------------------------------------------------------------------------------------------------------
    Column {
        visible: !!root.s && !root.icloud.signedIn && !root.writer
        width: parent.width
        spacing: 12
        Said { font.pixelSize: Theme.size.body; text: "New photos from your iPhone come to this computer by themselves, without a Mac: to iCloud in your photos, by year and month. Your own library and the Shared Library come, shared albums and hidden photos don’t." }
        Said { font.pixelSize: Theme.size.body; text: "iCloud is only read. Nothing there is changed or deleted, and what you delete here doesn’t come again." }
        Said { text: "On the iPhone, Settings › your name › iCloud › Access iCloud Data on the Web has to be on. With Advanced Data Protection it hasn’t been tried." }
        AppNote { width: parent.width; c: root.c; closable: false; selectable: true; text: root.s && root.s.trouble ? root.s.trouble.text : "" }
    }
    AppButton {
        id: signIn
        visible: !!root.s && !root.icloud.signedIn && !root.writer
        c: root.c; large: true; strong: true
        glyph: "log-in"; label: "Sign In to iCloud…"; cap: "i"
        onClicked: root.signInAsked()
    }

    // How it stands ------------------------------------------------------------------------------------------------------
    Column {
        visible: root.icloud.signedIn
        width: parent.width
        spacing: 6
        Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText; text: root.s ? root.s.account || "" : ""; font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text }
        Said {
            visible: !!root.state && !root.state.tone && text !== ""
            text: !root.state ? "" : root.state.title + (root.state.note ? "  ·  " + root.state.note : "")
        }
        Said { visible: !!root.state && !root.state.tone && text !== ""; text: root.state ? root.state.more : "" }
        AppProgress { width: parent.width; visible: root.fetching; c: root.c; busy: visible }
        Said {
            visible: root.set && !!root.s && !!root.s.last && !root.fetching
            text: visible ? "Last looked " + root.when(root.s.last.at) + "  ·  " + ICloudWords.came(root.s) : ""
        }
    }
    AppNote {
        width: parent.width
        c: root.c
        closable: false; selectable: true
        tone: root.state && root.state.tone === "bad" ? root.c.danger : Theme.caution
        text: root.icloud.signedIn && root.state && root.state.tone ? root.state.title + ". " + root.state.more : ""
    }
    Column {
        id: failed
        readonly property int most: 20
        readonly property var rows: root.set && root.s ? root.s.failed : []
        visible: rows.length > 0
        width: parent.width
        spacing: 10
        Repeater {
            model: failed.rows.slice(0, failed.most)
            Column {
                id: one
                required property var modelData
                width: failed.width
                spacing: 2
                Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText; text: one.modelData.file; font.family: root.c.mono; font.pixelSize: Theme.size.small; color: root.c.text }
                Said { text: one.modelData.why }
            }
        }
        Said { visible: failed.rows.length > failed.most; text: "and " + (failed.rows.length - failed.most) + " more (photos icloud in a terminal has them all)" }
    }
    AppButton {
        id: again
        visible: root.icloud.again && !root.writer
        c: root.c; large: true; strong: true
        glyph: "log-in"; label: "Sign In Again…"; cap: "i"
        onClicked: root.signInAsked()
    }

    // What comes ------------------------------------------------------------------------------------------------------
    ICloudChoice {
        id: choice
        visible: root.choosing
        width: parent.width
        c: root.c
        icloud: root.icloud
        changing: root.changing
        onDone: root.done()
        onChosen: { root.changing = false; root.done() }
        onGivenUp: { root.changing = false; root.done() }
    }
    Column {
        visible: root.set
        width: parent.width
        spacing: 8
        Row {
            spacing: 10
            AppCheck {
                c: root.c
                label: "Fetch new photos by themselves"
                on: !!root.s && root.s.auto
                // The click turned on itself: the setting is the truth from here on
                onToggled: { on = Qt.binding(() => !!root.s && root.s.auto); root.toggle() }
            }
            KeyCap { anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "s" }
        }
        Said { text: "Looked for " + ICloudWords.every(root.s ? root.s.every : 30) + ", whether Photos is open or not. They wait while the network is metered, as a phone’s is." }
    }
    Said { visible: root.set; text: !root.s || !root.s.setUp ? "" : root.s.since ? "What comes: photos added to iCloud since " + root.day(root.s.since) : "What comes: everything in iCloud" }
    Flow {
        visible: root.icloud.signedIn
        width: parent.width
        spacing: 8
        AppButton {
            id: fetchNow
            visible: root.set && !root.fetching && !root.icloud.again
            enabled: !root.icloud.busy
            c: root.c; large: true; glyph: "cloud-download"; label: "Fetch Now"; cap: "u"
            onClicked: root.icloud.start(false)
        }
        AppButton { id: stop; visible: root.set && root.fetching; enabled: !root.icloud.busy; c: root.c; large: true; glyph: "circle-stop"; label: "Stop"; cap: "u"; onClicked: root.icloud.stop() }
        AppButton { id: change; visible: root.set && !root.fetching && !root.icloud.again; c: root.c; large: true; quiet: true; label: "Change What Comes…"; cap: "c"; onClicked: { choice.show(); root.changing = true } }
        AppButton { id: out; enabled: !root.icloud.busy; c: root.c; large: true; quiet: true; glyph: "log-out"; label: "Sign Out…"; cap: "x"; onClicked: root.signOutAsked() }
    }
}

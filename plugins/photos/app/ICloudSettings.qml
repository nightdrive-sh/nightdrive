import QtQuick
import qs
import qs.kit
import "ICloudWords.js" as ICloudWords

// Settings' From iCloud: signing in (ICloudSignIn), which photos are downloaded (ICloudChoice, before the first download and when it is
// changed), whether that is automatic, how it has gone, and the way out
Column {
    id: root
    required property QtObject c
    required property var icloud            // ICloud.qml
    required property var day               // day(seconds): when, in a sentence
    property string writer: ""              // the computer that keeps this library, when this one only looks at its cloud
    signal signInAsked()
    signal signOutAsked()
    signal done()                           // the keys back to the panel
    spacing: 14
    readonly property var s: icloud.status
    readonly property var state: icloud.state
    readonly property string often: ICloudWords.every(s && s.every || 30)
    property bool changing: false
    readonly property bool out: !!s && !icloud.signedIn && !writer
    readonly property bool choosing: !!s && icloud.signedIn && !writer && !icloud.again && (!s.setUp || changing)
    readonly property bool set: !!s && icloud.signedIn && !writer && s.setUp && !changing
    readonly property bool fetching: icloud.now !== null && icloud.now.what !== "look"

    // Apple asks to sign in again: that is said on the page itself, which the choice has the place of
    readonly property bool again: icloud.again
    onAgainChanged: if (again) changing = false

    function show() { changing = false; choice.show() }
    function key(e) {
        for (const b of [signIn, fetchNow, stop, change, leave])
            if (b.visible && b.enabled && e.text === b.cap) { b.clicked(); return true }
        if (e.text === "s" && set) { toggle(); return true }
        return choosing && choice.key(e)
    }
    function toggle() { if (!icloud.busy) icloud.auto(!s.auto) }

    AppSettingsText { visible: root.writer !== ""; c: root.c; font.pixelSize: Theme.size.body; text: root.writer + " writes this library, and this computer only looks at it. Turn on photos from iCloud there." }

    AppSettingsSection {
        visible: root.s !== null && !root.writer && !root.changing
        c: root.c; title: "New photos"
        AppSettingsRow {
            c: root.c
            glyph: root.out || !root.state ? "cloud" : root.state.glyph; tone: root.state ? root.state.tone : ""
            title: root.out && !(root.state && root.state.tone) ? "Not signed in" : root.state ? root.state.title : ""
            note: root.out && !(root.state && root.state.tone) ? "Sign in to download new photos from your iPhone automatically." : !root.state ? ""
                : root.state.more || root.state.note || (root.s.last ? ICloudWords.last(root.s, root.day) : "New photos are looked for " + root.often + ".")
            part: root.fetching ? -1 : undefined
            AppButton { id: signIn; visible: root.out || root.icloud.again; c: root.c; strong: true; label: "Sign In…"; cap: "i"; onClicked: root.signInAsked() }
            AppButton { id: fetchNow; visible: root.set && !root.fetching && !root.icloud.again; enabled: !root.icloud.busy; c: root.c; label: "Download Now"; cap: "u"; onClicked: root.icloud.start(false) }
            AppButton { id: stop; visible: root.set && root.fetching; enabled: !root.icloud.busy; c: root.c; label: "Stop"; cap: "u"; onClicked: root.icloud.stop() }
            below: Column {
                id: failed
                readonly property int most: 20
                readonly property var rows: root.set && root.s && !root.fetching ? root.s.failed : []
                visible: rows.length > 0
                x: 33; width: parent.width - x
                spacing: 8
                Repeater {
                    model: failed.rows.slice(0, failed.most)
                    Column {
                        id: one
                        required property var modelData
                        width: failed.width
                        spacing: 2
                        Text { width: parent.width; elide: Text.ElideMiddle; textFormat: Text.PlainText; text: one.modelData.file; font.family: root.c.mono; font.pixelSize: Theme.size.small; color: root.c.text }
                        AppSettingsText { c: root.c; text: one.modelData.why }
                    }
                }
                AppSettingsText { visible: failed.rows.length > failed.most; c: root.c; text: "and " + (failed.rows.length - failed.most) + " more (photos icloud in a terminal has them all)" }
            }
        }
        AppSettingsRow {
            visible: root.set
            c: root.c
            glyph: "cloud-download"; title: "Download new photos automatically"; note: root.often[0].toUpperCase() + root.often.slice(1) + ", but not on mobile data"
            AppSettingsSwitch { c: root.c; cap: "s"; on: !!root.s && root.s.auto; onToggled: root.toggle() }
        }
        AppSettingsRow {
            visible: root.set
            c: root.c
            glyph: "images"; title: "Which photos"; note: !root.s || !root.s.setUp ? "" : root.s.since ? "Photos added since " + Regional.format(root.s.since, "medium") : "All photos"
            AppButton { id: change; visible: !root.fetching && !root.icloud.again; c: root.c; label: "Change"; cap: "c"; onClicked: { choice.show(); root.changing = true } }
        }
    }
    AppSettingsText { visible: root.out; c: root.c; text: "First, on your iPhone, turn on Settings › your name › iCloud › Access iCloud Data on the Web. Photos never changes or deletes anything in iCloud. Shared albums and hidden photos are not downloaded." }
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
    AppSettingsSection {
        visible: root.icloud.signedIn && !root.changing
        c: root.c; title: "Account"
        AppSettingsRow {
            c: root.c
            glyph: "circle-user"; title: root.s ? root.s.account || "" : ""; note: "Your Apple account"
            AppButton { id: leave; enabled: !root.icloud.busy; c: root.c; label: "Sign Out…"; cap: "x"; onClicked: root.signOutAsked() }
        }
    }
}

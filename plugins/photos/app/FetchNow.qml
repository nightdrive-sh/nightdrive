import QtQuick
import "CloudWords.js" as CloudWords
import "ICloudWords.js" as ICloudWords

// ⌘R: new photos from iCloud now, and then what is new here to Photos Cloud, with a card that says so all along and what came of it in the
// end. And a fetch by itself as Photos is opened. The runs are apart from the window (ICloud.qml, Cloud.qml): closing it stops none
Item {
    id: root
    required property var icloud
    required property var cloud
    required property var toast
    signal signInAsked()
    property var fetching: null             // the fetch waited for: { ended: how many had when it was asked for, seen: it has been at work, looks: since }
    property var told: null                 // what came of it, while the cloud is asked what is to go: { text, bad }
    property bool early: false              // asked before it was known how they stand
    readonly property bool busy: early || fetching !== null || told !== null
    readonly property bool known: icloud.status !== null && cloud.status !== null
    readonly property int fresh: 300        // s that a fetch is good for when Photos is opened
    property string card: ""                // the words of the card shown last: one the user has closed, or another's, isn't written over

    function go() {
        if (busy) return
        if (!known) { early = true; say("Looking for new photos…"); icloud.refresh(); cloud.refresh(); return }
        if (cloud.reads || !icloud.signedIn || !icloud.status.setUp) { send(null); return }
        if (icloud.again) { send({ text: "Apple asks to sign in again", bad: true, signIn: true }); return }
        asks = 0
        fetching = { ended: icloud.status.ended, seen: false, looks: 0 }
        say("Looking in iCloud…")
        icloud.run(["start"], got => { if (got.error) fetched({ text: got.error.text, bad: true }) })
    }
    function say(text) { card = text; toast.show(text, { busy: true }) }

    // One of them can't be asked how it stands (a full disk): ⌘R is there to be pressed again
    Timer { interval: 20000; running: root.early; onTriggered: { root.early = false; root.end({ text: "Photos can’t tell how iCloud and Photos Cloud stand", bad: true }) } }
    onKnownChanged: {
        if (early) { early = false; go(); return }
        const s = icloud.status
        // It waits itself for the network, and longer after one that failed
        if (s.setUp && s.auto && s.signed === "yes" && !cloud.reads && !(s.last && Math.abs(Date.now() / 1000 - s.last.at) < fresh)) icloud.run(["start", "--auto"], () => {})
    }

    // The fetch -----------------------------------------------------------------------------------------------------------
    // It is asked how it stands, as the file that tells it (ICloud.qml) may have come and gone before the window looked at it. Less and less
    // often while it is at work: that may take hours
    property int asks: 0
    Timer {
        interval: root.icloud.now ? Math.min(15000, 1000 + 250 * root.asks) : 1000
        repeat: true
        running: root.fetching !== null
        onTriggered: { root.asks++; root.icloud.refresh() }
    }
    Connections {
        target: root.icloud
        function onNowChanged() {
            const now = root.icloud.now
            if (!root.fetching || !now) return
            root.fetching.seen = true
            root.fetching.looks = 0
            if ((now.done || now.bytes) && root.toast.text === root.card) root.say("Downloading from iCloud  ·  " + ICloudWords.found(now))
        }
        function onStatusChanged() {
            const f = root.fetching, s = root.icloud.status
            if (!f || !s || root.icloud.now) return
            if (s.ended !== f.ended) root.fetched(ICloudWords.fetched(s))
            // Stopped by the user, or it never began: signing in has its lock, say
            else if (++f.looks > (f.seen ? 5 : 20)) root.fetched(f.seen ? { text: "Downloading from iCloud was stopped", bad: false } : { text: "Downloading from iCloud didn’t begin", bad: true })
        }
    }
    function fetched(what) { fetching = null; send(what) }

    // Then the cloud -------------------------------------------------------------------------------------------------------
    // what: fetched()'s; null when nothing is fetched here
    function send(what) {
        if (!cloud.on) { end(what || { text: "Photos from iCloud and Photos Cloud aren’t on: ⌘, has both", bad: false }); return }
        if (cloud.reads) { cloud.start("refresh"); end({ text: "Looking for new photos in the cloud", bad: false }); return }
        told = what || { text: "", bad: false }
        if (!what) say("Looking for new photos…")
        cloud.refresh()
    }
    Connections {
        target: root.cloud
        function onAsked() {
            const s = root.cloud.status, n = s && s.waiting ? s.waiting.count : 0, what = root.told
            if (!what) return
            root.told = null
            if (s && s.error) { root.end(what.bad ? what : { text: (what.text ? what.text + "  ·  " : "") + s.error.text, bad: true }); return }
            if (!n) { root.end(what.text ? what : { text: "Nothing new to upload", bad: false }); return }
            root.cloud.start("upload", [], got => {
                // Busy with something else, or with the end of the fetch's own upload: these go by themselves after it
                const wrong = got.error && got.error.kind !== "busy" ? got.error.text : "", up = got.error ? wrong || "Photos Cloud is at work" : "uploading " + CloudWords.files(n)
                root.end({ bad: what.bad || wrong !== "", signIn: what.signIn, text: what.text ? what.text + "  ·  " + up : up[0].toUpperCase() + up.slice(1) })
            })
        }
    }
    function end(what) { card = ""; toast.show(what.text, what.signIn ? { danger: true, action: "Sign In", run: () => signInAsked() } : { danger: what.bad }) }
}

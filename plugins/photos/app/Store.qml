import QtQuick
import Quickshell
import Quickshell.Io
import "kit/FilePath.js" as FilePath

// The library as the window has it, all of it `photos`' answers (bin/photos, lib/): a view's photos and the folders,
// read again as `photos watch` says something changed, and where a photo's thumbnail and its picture are.
//   view ("" the timeline, "/trash", else a folder's path), photos (newest first), folders, ready, reading, wrong
// What changes the library is Changes.qml's; while it does, the photos shown stay as they are (held).
Item {
    id: root
    // The plugin's own command, by its path: the compositor's PATH may not have ~/.local/bin
    readonly property string command: Quickshell.shellDir + "/../bin/photos"
    readonly property string trash: "/trash"        // no folder's name: a path in the library has no slash first

    property string view: ""
    property var photos: []
    property string shown: "/"                      // the view photos are of, once its answer has come
    property string library                          // the library's folder
    property var folders: []
    property int timelineCount: 0
    property int trashCount: 0
    property string wrong                           // why there is nothing to show
    property string trouble                         // why the library can't be gone through, until the watch gets on with it
    signal arrived(string view)
    signal notFetched()                             // an original didn't come from the cloud: it may be damaged there
    signal upToDate(string view)                    // photos are what the library has now, changed or not

    readonly property bool ready: shown === view
    // The library is still being gone through: nothing yet, or more to come
    property bool looked: false
    property int pending: 0
    readonly property bool reading: !looked || pending > 0
    // Gone through, and the photos shown were read after it: a read that began before may end after the watch's word
    readonly property bool current: !reading && list.stamp === stamp

    // Whether the photos shown are of an answer read after the library had been gone through: none of them then means that
    // there are none. A stamp is after another by its number, too long for a JavaScript one. One that is ahead of the watch's
    // word by a billion is another index's, which starts from the time in ns: made anew, it hasn't been gone through
    property string seen                            // the stamp of the answer photos are of
    readonly property bool sure: ready && !reading && !before(seen, stamp) && seen.slice(0, -9) === stamp.slice(0, -9)
    function before(a, b) { return a.length !== b.length ? a.length < b.length : a < b }

    // Opened again, a view shows at once as it was last, and then as it is
    property var kept: ({})
    function open(name) {
        if (name === view && ready) return
        seen = ""                       // before the view: back in the one still shown, its photos aren't there yet
        view = name
        wrong = ""
        const k = kept[name]
        if (k) take(name, k.text, k.photos)
        read()
    }
    function take(name, text, list) {
        kept[name] = { text: text, photos: list }
        if (name === "") timelineCount = list.length
        if (name === trash) trashCount = list.length
        if (name !== view) return
        photos = list
        shown = name
        arrived(name)
    }

    // A view's photos -------------------------------------------------------------------------------------------------
    // A change is being made: an answer from the middle of it would have a photo gone from here and not yet there. A view
    // with nothing to show yet is read all the same
    property bool held: false
    property bool late: false
    onHeldChanged: if (!held && late) { late = false; again() }
    function again() { read(); readFolders() }
    // The watch's word that the index has another stamp: only what was answered before that is read again, as a change made
    // here is read as it ends, before the watch has seen it. A read under way is looked at as it ends (behind)
    property string stamp
    function follow() {
        if (held && ready) { late = true; return }
        if (list.running) list.behind = true; else if (list.stamp !== stamp) read()
        if (tree.running) tree.behind = true; else if (tree.stamp !== stamp) readFolders()
    }
    // An answer without its stamp, which comes first in it: the rest may be what is shown already
    function rest(text) { return text.slice(text.indexOf(",")) }
    function stampOf(text) { return text.slice(0, text.indexOf(",")).replace(/\D/g, "") }
    // Photos that leave the view, at once: the next key is then on the next photo, not on one already on its way
    function drop(files) {
        const gone = new Set(files), left = photos.filter(p => !gone.has(p.file))
        if (left.length < photos.length) take(view, "", left)
    }
    function read() {
        if (held && ready) { late = true; return }
        if (list.running) { list.again = true; return }
        list.of = view
        list.command = [command].concat(view === trash ? ["trash"] : view ? ["folder", "./" + view] : ["timeline"], ["--json", "--cached"])
        list.running = true
    }
    Process {
        id: list
        property string of
        property bool again: false
        property bool behind: false
        property string stamp
        stdout: StdioCollector { id: said }
        stderr: StdioCollector { id: complaint }
        onExited: code => {
            const was = root.kept[of], text = root.rest(said.text)
            if (code === 0) stamp = root.stampOf(said.text)
            const more = again || of !== root.view || behind && stamp !== root.stamp
            again = behind = false
            if (root.held && of === root.shown) root.late = true
            else if (code === 0 && !(was && was.text === text)) root.answered(of, said.text, text)
            else if (code === 0) root.wrong = ""
            else if (of === root.view) root.refused(complaint.text.trim().replace(/^photos: /, "") || "The library can't be read.")
            if (code === 0 && of === root.shown && !root.late) root.seen = stamp
            if (code === 0 && !more && !root.late) root.upToDate(of)
            if (more) root.read()
        }
    }
    // Photos shown already stay; a view with none yet says why. A folder that went is left when the folders come
    // (shell.qml). Asked again after a while: the index was busy, the disk full
    function refused(why) {
        console.warn(why)
        wrong = why
        if (!ready) { photos = []; shown = view; arrived(view) }
        retry.start()
    }
    Timer { id: retry; interval: 5000; onTriggered: root.read() }
    function answered(name, whole, text) {
        let got
        try { got = JSON.parse(whole) } catch (e) { if (name === view) refused("The library's answer can't be read."); return }
        wrong = ""
        library = got.root
        thumbs = { small: FilePath.url(got.thumbs.small), large: FilePath.url(got.thumbs.large) }
        const all = got.photos || []                // the Trash's come in one list, by when each goes
        for (const m of got.months || []) for (const p of m.photos) all.push(p)
        take(name, text, all)
    }

    // The folders -----------------------------------------------------------------------------------------------------
    function readFolders() { if (tree.running) tree.again = true; else tree.running = true }
    Process {
        id: tree
        property bool again: false
        property bool behind: false
        property string stamp
        property string rows                // the folders as text: the sidebar is made anew only for others
        command: [root.command, "folders", "--json", "--cached"]
        stdout: StdioCollector { id: names }
        onExited: code => {
            if (code === 0) try {
                const got = JSON.parse(names.text), now = JSON.stringify(got.folders)
                stamp = got.stamp
                root.timelineCount = got.timeline           // here too, as the timeline isn't read while a folder shows
                root.trashCount = got.trash
                if (now !== rows) { rows = now; root.folders = got.folders }
            } catch (e) {}
            const more = again || behind && stamp !== root.stamp
            again = behind = false
            if (more) running = true
        }
    }

    // What changes ----------------------------------------------------------------------------------------------------
    // Kept running: it also draws the thumbnails. One that ended (its program was updated, the disk full) starts again
    Process {
        id: watch
        property bool anew: false           // one before it ended: thumbnails drawn meanwhile are told of by none
        command: [root.command, "watch"]
        running: true
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.thumbs) root.drew(d.thumbs)
                if (!d.changed) return
                root.stamp = d.changed.stamp        // first: gone through with the stamp before would be sure
                root.pending = d.changed.pending
                root.looked = true
                root.trouble = ""
                changes.start()
            }
        }
        stderr: SplitParser { onRead: line => {
            console.warn(line)
            // Of one that got on with it, only its own words on the scan: a thumbnail that failed holds nothing up
            if (!root.looked || root.pending > 0 && /^photos: (?!thumbnails: )/.test(line)) root.trouble = line.replace(/^photos: /, "")
        } }
        onExited: revive.start()
    }
    Timer { id: revive; interval: 5000; onTriggered: { watch.anew = true; watch.running = true } }
    // Together, while many come one after another (a camera's card being copied)
    // What is wrong is cleared by a read that goes well, so there is one then, whatever the stamp
    Timer { id: changes; interval: 60; onTriggered: if (watch.anew || root.wrong) { watch.anew = false; root.again() } else root.follow() }
    Component.onCompleted: again()

    // The thumbnails --------------------------------------------------------------------------------------------------
    property var thumbs: ({ small: "", large: "" })
    property var drawn: ({})                        // the keys drawn since the photos were read
    property int drawnCount: 0
    function drew(keys) { for (const k of keys) drawn[k] = true; drawnCount += keys.length }
    function has(photo) { return photo.thumb || drawn[photo.key] === true }
    // seen: drawnCount, so what asks is asked again as more are drawn
    function thumb(photo, size, seen) { return has(photo) ? thumbs[size] + "/" + photo.key : "" }

    // What the window shows now is drawn before the rest
    property var asked: ({})
    property var waiting: []
    function want(list) {
        waiting = list.filter(p => !has(p) && !asked[p.key])
        drawNext()
    }
    function drawNext() {
        if (first.running || !waiting.length) return
        const some = waiting.slice(0, 40)
        waiting = waiting.slice(40)
        for (const p of some) asked[p.key] = true
        first.command = [command, "thumbs"].concat(some.map(p => "./" + p.file))
        first.running = true
    }
    Process {
        id: first
        stdout: SplitParser { onRead: line => { try { root.drew([JSON.parse(line).key]) } catch (e) {} } }
        onExited: root.drawNext()
    }

    // A photo whole ---------------------------------------------------------------------------------------------------
    // Qt reads these kinds itself; for another, and for one it fails at, `photos view` gives a file
    readonly property var own: /\.(jpe?g|png|gif|bmp)$/i
    // What it gave: { url ("" for none), copy (one of its own), ok (it has shown) }, by the content and the path, as a
    // moved photo has the same content. The URLs end in a # part, or the Image would take a file's new content for the old
    property var pictures: ({})
    property int pictureCount: 0
    function idOf(photo) { return photo.key + " " + photo.file }
    function whole(photo, seen) {
        const got = pictures[idOf(photo)]
        if (got) return got.url
        const url = photo.here && own.test(photo.file) && !FilePath.raw(photo.file) ? FilePath.url(library + "/" + photo.file) : ""
        return url && url + "#" + photo.key
    }
    function unreadable(photo, seen) { const got = pictures[idOf(photo)]; return !!got && got.url === "" }
    // Its original is only in the cloud, and `photos view` hasn't brought it yet
    property var fetching: null                     // { file, got, of }: how far the one on its way is
    function coming(photo, seen) { return !photo.here && !pictures[idOf(photo)] }
    function showed(photo) { const got = pictures[idOf(photo)]; if (got) got.ok = true }

    // failed: Qt couldn't read what whole() gave. An original then needs a copy, and a copy that has shown was cleared
    // from the cache since: made again. One that never showed won't
    property var wanted: null
    function wantWhole(photo, failed) {
        const got = pictures[idOf(photo)]
        if (got && got.url && !failed) return
        if (failed && got && got.copy && !got.ok) { keepPicture(photo, "", true); return }
        wanted = { photo: photo, copy: failed || photo.here && own.test(photo.file) }
        if (!copy.running) copyNext()
    }
    function keepPicture(photo, url, copied) {
        pictures[idOf(photo)] = { url: url && url + "#" + (pictureCount + 1), copy: copied, ok: false }
        pictureCount++                      // whoever shows it asks again
    }
    function copyNext() {
        if (!wanted) return
        copy.of = wanted
        wanted = null
        copy.path = ""
        copy.command = [command, "view", "./" + copy.of.photo.file, "--json", "--cached", "--told"].concat(copy.of.copy ? ["--copy"] : [])
        copy.running = true
    }
    Process {
        id: copy
        property var of
        property string path
        // A line for each second of a fetch from the cloud, { got, of } in bytes, and the answer last
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.path) copy.path = d.path; else root.fetching = { file: copy.of.photo.file, got: d.got, of: d.of }
            }
        }
        stderr: SplitParser { onRead: line => console.warn(line) }
        onExited: code => {
            root.fetching = null
            root.keepPicture(of.photo, code === 0 && path ? FilePath.url(path) : "", of.copy)
            if (code !== 0 && !of.photo.here) root.notFetched()
            root.copyNext()
        }
    }

    // `photos info` of one: info.file says whose it is
    property var info: null
    property string about
    function look(photo) { about = photo ? photo.file : ""; if (photo && !facts.running) lookNext() }
    function lookNext() {
        facts.of = about
        facts.command = [command, "info", "./" + about, "--json", "--cached"]
        facts.running = true
    }
    Process {
        id: facts
        property string of
        stdout: StdioCollector { id: told }
        onExited: code => {
            if (code === 0) try { root.info = JSON.parse(told.text) } catch (e) {}
            if (root.about && root.about !== of) root.lookNext()
        }
    }
}

import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Wrap.js" as Wrap

// One open file: its text in a field of its own (so each file keeps its own undo, cursor and scroll while another is
// shown), saved on ⌘S through lib/textfile.py. Nothing is saved by itself: a config file half written would be read by
// whatever watches it (Hyprland, Quickshell reload on save), so the file changes only when the user says so.
//
// base is the text the file had when last read or written. The file is watched: changed elsewhere while nothing here is
// unsaved, the field takes the new text; with unsaved changes it is a conflict for the user to settle (DocBar: keep
// mine, or take theirs). A save is only written over base (--expect), never over a change made meanwhile unasked.
//
// An untitled doc (⌘N, #4310) has no file behind it yet: path is "", dir the folder its first save starts the picker
// in. Its first ⌘S asks where it goes (choosePath, the window's picker), then it is an ordinary file; cancelled, it
// stays untitled. Empty it isn't dirty, so it closes without asking.
Item {
    id: root
    required property QtObject c
    required property string script            // lib/textfile.py
    property string path: ""
    property string name: ""
    property string dir: ""
    property bool crlf: false
    property bool writable: true
    property string base: ""
    property bool dirty: false
    property bool conflicted: false
    property bool gone: false                   // the file was removed or renamed elsewhere: ⌘S writes it again
    property bool unbroken: false               // has a word too long to wrap at words (Wrap.js)
    property bool untitled: false               // no file behind it yet (⌘N)
    property var choosePath: null               // function(doc, then(path)): the window's Save picker; "" cancelled
    property bool saving: false                 // from ⌘S, an untitled one's picker too, to its answer
    property var again: []                      // the then of each save asked for meanwhile
    property int writes: 0
    // The picker's suggestion: an untitled doc that has a file's name (shell.qml: rescue) keeps it
    readonly property string saveName: /^Untitled( \d+)?$/.test(name) ? name + ".txt" : name
    readonly property alias area: area
    // The name its unsaved text is kept under on disk (TextKeep), its own from the start: by its path, two windows' texts
    // of one file would replace each other
    property string draft: [Quickshell.processId, Date.now(), Math.floor(Math.random() * 1e9)].join("-") + ".json"
    property int rev: 0                         // one more for each change of what is kept: the text, its base, its file
    property string origin: ""                  // with a conflict put back (restore): the md5 its text started from
    onConflictedChanged: if (!conflicted) origin = ""
    signal message(string text, bool danger)
    signal saved()
    signal edited()                             // the text, the cursor or what is saved: TextKeep keeps it
    onBaseChanged: { rev++; edited() }
    onGoneChanged: { rev++; edited() }

    readonly property string status: untitled ? "Not saved yet" : gone ? "Removed elsewhere" : conflicted ? "Changed elsewhere"
        : !writable ? "Read only" : io.busy ? "Saving…" : dirty ? "Edited" : ""

    // info: textfile.py read's answer
    function load(info) {
        path = info.path; name = info.name; dir = info.dir; crlf = info.crlf; writable = info.writable
        base = info.text
        put(info.text)
        area.cursorPosition = 0
        dirty = false
    }

    // A huge word is known before the text is laid out; that there is none any more only after (onTextChanged), or the
    // old text would be wrapped at words for nothing
    function put(text) {
        if (Wrap.unbroken(text)) unbroken = true
        area.text = text
    }

    // An empty untitled doc (⌘N): name "Untitled", "Untitled 2" …; folder where its first save starts
    function startUntitled(newName, folder) {
        untitled = true; path = ""; name = newName; dir = folder; crlf = false; writable = true
        base = ""
        area.text = ""
        dirty = false
    }

    // Its scroll, kept with it (TextKeep)
    readonly property int scrolled: scroll.place ? scroll.place.y : 0
    onScrolledChanged: edited()
    KeepScroll { id: scroll; view: flick }

    // As it was before a reload or when the window closed (TextKeep.entry): its unsaved text over the file, still
    // unsaved; a conflict if the file has changed since that text started from it
    function restore(kept) {
        if (typeof kept.text === "string") {
            put(kept.text)
            dirty = kept.text !== base
            conflicted = dirty && Qt.md5(base) !== kept.base
            origin = conflicted ? kept.base || "" : ""      // kept again it is still a conflict, not one with base
        }
        area.cursorPosition = Math.min(kept.cursor || 0, area.length)
        scroll.resume({ y: kept.y })
    }

    // then(ok): after the save, ok when it was written (quitting and closing wait for it)
    // One at a time: asked for again while one runs (⌘S held, then the button, quit's Save), it waits for that one and
    // writes what was typed since
    function save(then, force) {
        if (saving) { again = again.concat([then || null]); return }
        if (untitled) { saveAs(then); return }
        if (!dirty && !gone) { if (then) then(true); return }
        if (conflicted && !force) {
            message(name + " was changed elsewhere: Keep mine writes over it", true)
            if (then) then(false)
            return
        }
        saving = true
        const text = area.text
        const argv = ["python3", script, "write", path, "--md5", Qt.md5(text)]
            .concat(force || gone ? [] : ["--expect", Qt.md5(base)], crlf ? ["--crlf"] : [])
        io.run(argv, text, (code, out, err) => {
            if (code === 0) {
                base = text
                gone = false; conflicted = false
                dirty = area.text !== base
                saved()
            } else if (code === 3) conflicted = true
            else message(err || name + " wasn't saved", true)
            finished(code === 0, then)
        })
    }
    // The save's answer; those who asked meanwhile get a save of what was typed since, or the same failure
    function finished(ok, then) {
        const more = again
        again = []
        saving = false
        if (ok) writes++
        const tell = done => more.forEach(m => { if (m) m(done) })
        if (then) then(ok)
        if (!more.length) return
        if (ok) save(tell)
        else tell(false)
    }
    // The first save of an untitled doc: where it goes is asked (the picker asks before replacing a file that is
    // there, so it is written without --expect); written, the doc is that file
    function saveAs(then) {
        if (!choosePath) { if (then) then(false); return }
        saving = true
        choosePath(root, picked => {
            if (!picked) { finished(false, then); return }
            const text = area.text
            io.run(["python3", script, "write", picked, "--md5", Qt.md5(text)], text, (code, out, err) => {
                let info = null
                if (code === 0) try { info = JSON.parse(out) } catch (e) {}
                if (info) {
                    path = info.path; name = info.name; dir = info.dir; writable = info.writable
                    untitled = false
                    base = text
                    dirty = area.text !== base
                    saved()
                } else message(err || name + " wasn't saved", true)
                finished(!!info, then)
            })
        })
    }
    function keepMine(then) { save(then, true) }
    function keepTheirs() { reread(true) }       // a conflict until theirs is here

    // The file changed on disk: read again, and taken in if nothing here is unsaved
    function reread(take) {
        if (io.busy) return                      // our own save: its answer says what the file has
        const at = writes
        reader.run(["python3", script, "read", path], null, (code, out, err) => {
            // Saved here since it was read: what it read may be older than base
            if (io.busy || at !== writes) { if (!io.busy) reread(take); return }
            if (code !== 0) {
                if (/isn't there/.test(err)) gone = true
                return
            }
            gone = false
            let info
            try { info = JSON.parse(out) } catch (e) { return }
            writable = info.writable
            // Taken even when it is base: a conflict put back (restore) has the file's text as its base already
            if (info.text === base && !take) return
            if (info.text === area.text) { base = info.text; dirty = false; conflicted = false }
            else if (!dirty || take) { replace(info.text); conflicted = false }
            else conflicted = true
        })
    }
    // The text replaced (taken from the file), the cursor kept where it was as far as it can be
    function replace(text) {
        const at = area.cursorPosition, top = flick.contentY
        base = text
        put(text)
        area.cursorPosition = Math.min(at, text.length)
        flick.contentY = Math.min(top, Math.max(0, flick.contentHeight - flick.height))
        dirty = false
    }

    // Find: the next place with what (case aside) after the cursor, or before it (back); round past the end. False
    // when it isn't in the text at all.
    function find(what, back) {
        if (!what) return false
        const t = area.text.toLowerCase(), w = what.toLowerCase()
        let i
        if (back) {
            i = t.lastIndexOf(w, area.selectionStart - 1)
            if (i < 0) i = t.lastIndexOf(w)
        } else {
            i = t.indexOf(w, area.selectionEnd)
            if (i < 0) i = t.indexOf(w)
        }
        if (i < 0) return false
        area.select(i, i + w.length)
        return true
    }
    function focusText() { area.forceActiveFocus() }

    Run { id: io }
    Run { id: reader }
    // Quickshell has a watcher for one file: an outside save (another editor, Claude, git) shows at once
    FileView {
        path: root.path
        preload: false
        watchChanges: true
        printErrors: false
        onFileChanged: root.reread(false)
    }

    Flickable {
        id: flick
        TouchScroll { view: flick }
        anchors.fill: parent
        clip: true
        contentHeight: area.y + area.height + 48
        boundsBehavior: Flickable.StopAtBounds

        // The cursor stays in sight as it moves or the text grows under it
        function follow(r) {
            const top = area.y + r.y, bottom = top + r.height
            if (top < contentY + 12) contentY = Math.max(0, top - 12)
            else if (bottom > contentY + height - 24) contentY = bottom - height + 24
        }

        // A click below the text puts the cursor at its end, as in any editor
        TapHandler { onTapped: { area.forceActiveFocus(); area.cursorPosition = area.length } }

        TextEdit {
            id: area
            x: 28; y: 16
            width: flick.width - 56
            height: Math.max(implicitHeight, flick.height - 64)
            textFormat: TextEdit.PlainText
            // Long lines (JSON, CSV) wrap rather than scroll sideways: between words, a word cut only when it is longer
            // than the line (#5016). Anywhere, as that is quick, when one is huge (Wrap.js).
            wrapMode: root.unbroken ? TextEdit.WrapAnywhere : TextEdit.Wrap
            selectByMouse: true
            persistentSelection: true
            readOnly: !root.writable
            activeFocusOnTab: false             // Tab is a tab in the text
            tabStopDistance: fm.advanceWidth(" ") * 4
            // The monospace, as code editors do: a config file's or a script's indents and a CSV's columns line up
            font.family: root.c.mono; font.pixelSize: Theme.size.body
            color: root.c.body
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            cursorDelegate: Rectangle { width: 2; color: root.c.primary; visible: area.cursorVisible }
            onCursorRectangleChanged: flick.follow(cursorRectangle)
            onTextChanged: { root.dirty = text !== root.base; root.unbroken = Wrap.unbroken(text); root.rev++; root.edited() }
            onCursorPositionChanged: root.edited()
            Keys.onPressed: e => TextKeys.key(e, area)
            FontMetrics { id: fm; font: area.font }
        }
    }
}

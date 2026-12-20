import QtQuick
import qs
import "ListEdit.js" as ListEdit
import "Markdown.js" as Markdown

// Writing a Markdown file in an app's window (Notes' note, Story's scene), formatted as it reads and written in as it
// is shown, as in a word processor (#4092): headings, bold, lists, task boxes and links, their marks out of sight. The
// file stays the user's Markdown, as it was typed: the text is MarkdownDoc's, which keeps the Markdown and draws it in
// the field (LiveMarkdown.js), each character at its own place, rather than Qt's own Markdown editing, which would
// write every file back in its own dialect. The formats are MarkdownHelp's keys (⌘B ⌘I ⌘K, Ctrl+1 … Ctrl+6, Tab nests) and
// the floating MarkdownFormatBar over a selection; ⌘⇧M shows the Markdown as it is, every mark, and back.
//
// It saves by itself a moment after typing stops, and whenever the app calls flush() (Esc, another file, quitting),
// through MarkdownSaver and the app's command (its `write`). base is the text the file had when the editor last read or
// wrote it: while the field still holds it nothing needs saving, and a save is only written over that text. A change
// made elsewhere meanwhile (Apostrophe, Claude) comes in through outside(): taken in when nothing here is unsaved, and
// otherwise held as a conflict for the user to settle, keepMine() or keepTheirs(). A conflict left unsettled (the window
// closing, another file opened) keeps what was written in a file of its own (aside(), named by asideTitle), so nothing
// is lost.
//
// merges (Tasks' note, #5003, where a session adds to the note while it is written in): the app's command merges what
// changed in the file meanwhile into a save by lines (MarkdownSaver's withBase), so a change from elsewhere with
// something unsaved here is saved at once with it, and only lines both changed are a conflict. fit: the editor as tall
// as its text, in a view of the app's that scrolls it (Tasks' page: the steps above the note, the tasks inside under
// it), caretMoved saying where the cursor is so that the view keeps it in sight.
//
// What the app adds stays in the app: Notes' new note left empty and its file named after its title (NoteEditor.qml).
// The app goes through the properties and functions here (text, cursor, focused, focusText, insert, edit, moveTo),
// never the text field inside: how the editor shows the Markdown is its own (#4092: formatted, written in as it
// reads). What an app draws over the text (Story's drafts, #4118) is its overlay, placed with rectAt and positionAt
// in the editor's own coordinates, and its keys come to keyFilter first: neither needs to know how the text is shown.
//
// Pictures (#4141): ![](path) is drawn as the picture, as wide as the text at most, and is one character to the keys.
// With filePath set, a picture dropped from Files or pasted (⌘V) is copied beside the file (imageDir) and linked where
// it was put; a click shows it big. MarkdownImages.qml has it all.
// Tables (#5263) are drawn as tables the same way, and are their Markdown with the cursor in them (MarkdownTables.qml).
Item {
    id: root
    required property QtObject c
    required property var command               // MarkdownSaver's: the app's command, by its path, or a list
    property int margin: 40
    property int maxWidth: 760                  // the text's width at most: lines longer than that read badly
    property int topMargin: 24
    // What the app shows over the text, scrolling with it (Notes' header: the title, written in where it is, the date
    // and file), headerGap above the text
    property Component header: null
    property int headerGap: 24
    // The part of the file the app shows itself, kept out of the text: a function (the file's text) that says how many
    // characters at its start it is (Notes: the heading that is the note's title, which its header shows). Written
    // back as it is; the places the editor's functions take and give count in the whole file all the same.
    property var split: null
    property string head: ""
    // What the file a conflicted text is kept in is named after: a function (id, text), as the file may no longer be the
    // one open, nor the app's own idea of it be about this one
    property var asideTitle: (id, text) => id.replace(/^.*\//, "").replace(/\.md$/, "")
    property var asideArgs: id => []            // create's own arguments for that file (Notes: the folder the note is in)
    property var fileName: id => id             // a file as the messages name it (Tasks: the task's #number)
    property var words: []                      // a search's words, lower case, marked in the text (Notes' search)
    // A line that is only an HTML comment shown as an empty line but with the cursor on it (Story's draft markers,
    // which its overlay marks instead, #4208)
    property bool hideComments: false
    property bool tagLinks: false               // each #tag a link: ⌘ and a click on one says so (tagClicked)
    property bool numberLinks: false            // each #123 a link the same (Tasks' task numbers): tagClicked("123")
    property bool merges: false                 // the command merges a save with what changed meanwhile (above)
    // A change from elsewhere taken in is a step of ⌘Z, and what was written before it stays one (Notes, where Claude
    // beside the note changes it, #5131); else the steps go with it
    property bool undoesOutside: false
    property bool fit: false                    // as tall as the text, scrolled by the app (above)
    signal caretMoved(real top, real bottom)    // fit: the cursor's line, in the editor's own coordinates
    // The open file, absolute (Notes' note, Story's text): its pictures are read from beside it, and others put there.
    // "" shows only pictures whose paths are absolute, and takes none in
    property string filePath: ""
    property string imageDir: ""                // where a picture put in is copied ("" the file's folder)
    property string imageBase: ""               // what its link is relative to ("" the file's folder)
    signal done()                               // Esc
    signal tagClicked(string tag)               // its name, without the #
    signal message(string text, bool danger)    // for the window's toast
    signal saved(string id, string text, var answer)    // the command's answer to a save of this file

    property string fileId: ""                  // the file being written, fixed until load() or clear()
    property var fileCommand: command           // the command it was opened with: Story's has its story in it
    property string base: ""
    property bool conflicted: false
    property bool closing: false                // the window is going: flush() keeps a conflicted text aside
    readonly property bool open: fileId !== ""
    readonly property bool dirty: open && text !== base
    readonly property bool busy: saver.busy
    readonly property string status: conflicted ? "Changed elsewhere" : saver.busy ? "Saving…" : dirty ? "Edited" : "Saved"
    readonly property string text: head + doc.text      // the file's Markdown as it is now, saved or not
    readonly property bool raw: doc.raw                 // the Markdown shown as it is (⌘⇧M)
    readonly property int cursor: head.length + area.cursorPosition    // where the cursor is in text
    // What is selected, the same way; both at the cursor with nothing selected
    readonly property int selectionStart: head.length + area.selectionStart
    readonly property int selectionEnd: head.length + area.selectionEnd
    readonly property bool focused: area.activeFocus    // the keyboard is in the text
    // The text has the keys in the window, in front or not (activeFocus goes with the window): AppKeep keeps it
    readonly property bool typing: area.focus
    // the link under the pointer, as a browser shows its address
    readonly property string hoveredLink: area.hoveredLink || tables.hoveredLink
    readonly property alias saver: saver                // its signals (Notes' discarded), and discard()
    readonly property alias doc: doc                    // its text and keys, for the kit's tests (markdowndoc_test.py)
    readonly property alias images: images              // its pictures' sizes, for the same
    readonly property alias tables: tables              // its tables' sizes, for the same

    function focusText() { if (open) area.forceActiveFocus() }
    // Text put in at the cursor, as if typed (one step of undo)
    function insert(text) { doc.insert(area.cursorPosition, text) }
    // The clipboard pasted as ⌘V does: for an app whose keyFilter took ⌘V to look for files first (Tasks' note, #5570)
    function paste() { if (open) doc.paste() }
    // Changes in order, each [at, text] (an insert) or [at, -n] (n characters removed) in the text the ones before
    // left, as one step of ⌘Z; then the cursor at cursor (-1: where they left it)
    function edit(changes, cursor) {
        const h = head.length
        const inBody = changes.map(c => [c[0] - h, c[1]])
        const at = cursor >= 0 ? cursor - h : ListEdit.moved(inBody, area.cursorPosition)
        doc.edit(inBody, at, at)
    }
    // The last step taken back (redo: made again) when it was a change from elsewhere: whether there was one
    function undoOutside(redo) {
        if (!open || conflicted || !(redo ? doc.redoesOutside : doc.undoesOutside)) return false
        if (redo) doc.redo(); else doc.undo()
        return true
    }
    // The text scrolled by d pixels (an app's Space and Page keys while the keyboard is elsewhere)
    function scroll(d) { flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + d)) }
    // The cursor at a place in the text, in sight
    function moveTo(position) { area.deselect(); area.cursorPosition = Math.max(0, Math.min(position - head.length, area.length)) }

    // The overlay's places, in the editor's own coordinates: where a place in the text is shown now (its line's height),
    // and the place shown at a point. Places in the field are places in the Markdown (MarkdownDoc), so these hold
    // with its marks hidden. They change as it scrolls (scrollY) and as it is drawn (drawn) or its width changes.
    // The overlay reads drawn rather than text: the Markdown changes a moment before the field has drawn it anew, and
    // a place asked for between the two isn't there yet
    readonly property string drawn: doc.shown
    readonly property real scrollY: flick.contentY
    readonly property real columnX: area.x              // the text's column: from here, columnWidth wide
    readonly property real columnWidth: area.width
    function rectAt(position) {
        const p = position - head.length
        if (p < 0 || p > area.length) return Qt.rect(0, 0, 0, 0)     // not in the field (yet: see drawn)
        const r = area.positionToRectangle(p)
        return Qt.rect(area.x + r.x, area.y + r.y - flick.contentY, r.width, r.height)
    }
    function positionAt(x, y) { return head.length + area.positionAt(x - area.x, y - area.y + flick.contentY) }
    // Drawn over the text and under the format bar, filling the editor: only what takes the mouse in it does
    property Component overlay: null
    // The app's keys in the text, before the editor's own: a function (event) that says true when it took the key
    property var keyFilter: null

    // A press at scenePoint is on the editor: its text, or the format bar over it (which fit puts outside it). An app
    // whose window watches presses lets go of the text on one that isn't (Tasks' note, #5003)
    function holds(scenePoint) {
        const inside = it => {
            const p = it.mapFromItem(null, scenePoint.x, scenePoint.y)
            return p.x >= 0 && p.y >= 0 && p.x < it.width && p.y < it.height
        }
        return inside(root) || (formatBar.visible && inside(formatBar))
    }

    // A key in the text: the formats' first (MarkdownHelp), then the editing's (MarkdownDoc). true when one took it.
    function key(e) { return help.key(e) || doc.key(e) }

    readonly property int saveDelay: 800        // ms after the last key: soon enough that little is ever unsaved

    // A file read in: its text, the cursor at cursor (-1: at the end, past the last newline: a text is mostly added to),
    // the keyboard in it unless focus is false (Story's tree opens files as its keys move)
    function load(id, text, cursor, focus) {
        autosave.stop()
        fileCommand = command
        fileId = id
        // Back in a file whose save hasn't answered (another was looked at meanwhile): what was written goes on from
        // there, saved or a conflict as if it had stayed open, not from the file as it was before it (#4772)
        const job = saver.unanswered(id)
        base = job && job.base !== null ? job.base : text
        if (job) text = job.text
        conflicted = false
        images.forget()
        const n = cut(text)
        head = text.slice(0, n)
        const body = text.slice(n)
        const at = cursor >= 0 ? Math.max(0, Math.min(cursor, text.length) - n) : body.replace(/\s+$/, "").length
        doc.reset(body, at)
        doc.cursorMoved()
        flick.contentY = 0
        if (focus !== false) area.forceActiveFocus()
    }
    // After a reload on save (AppKeep): the file as it was read (base), with what was written and not yet saved (text)
    // over it, which saves a moment later as typing would; a file changed meanwhile is a conflict, as while writing
    function resume(id, text, base, cursor, focus) {
        load(id, base, cursor, focus)
        if (text === base || text.slice(0, head.length) !== head) return
        doc.reset(text.slice(head.length), Math.max(0, Math.min(cursor, text.length) - head.length))
        doc.cursorMoved()
    }
    // No file: the field empty, nothing to save (flush() first, when what was written should be kept). A conflict's
    // text, which flush() can't save, is kept aside, unless drop.
    function clear(drop) {
        autosave.stop()
        if (!drop && dirty && conflicted) aside()
        fileId = ""; base = ""; conflicted = false; head = ""
        doc.reset("", 0)
    }
    function flush(close) {
        autosave.stop()
        if (close) closing = true
        if (dirty && conflicted && closing) aside()
        else if (dirty && !conflicted) saver.save(fileId, text, base)
    }
    function stopSaving() { autosave.stop() }
    // What isn't known to be in its file, as plain values: the saves not answered, then what is written since (or held
    // in a conflict). An app keeps it over a reload, which ends a save under way and empties the field, and the new
    // window's putBack(unsaved) saves it, whatever is open there by then: load() goes on from a save not answered (#5080)
    readonly property var unsaved: {
        const jobs = saver.pending
        if (!dirty) return jobs
        const now = { kind: "save", id: fileId, command: [].concat(fileCommand), text: text, base: base }
        const last = jobs.filter(j => saver.sameFile(j, now)).pop()      // an earlier one may hold a text gone back to
        return last && last.text === text ? jobs : jobs.concat([now])
    }
    function putBack(unsaved) { saver.putBack(unsaved) }
    function aside() { keepAside(fileId, text) }
    function keepAside(id, text) { saver.keepAside(id, asideTitle(id, text), text, asideArgs(id)) }

    // The conflict's two ways out: theirs is the file's text as it is now. merges: mine merged with what changed
    // elsewhere, mine where lines clash, so a line added meanwhile elsewhere in the file isn't written over
    function keepMine() { conflicted = false; saver.save(fileId, text, merges ? base : null, merges) }
    function keepTheirs(theirs) { conflicted = false; take(theirs) }

    // The text in the field replaced (a change from elsewhere), the cursor kept where it was as far as it can be: by
    // the text before it, so lines added above it don't move it into other words
    function take(text) {
        const at = area.cursorPosition, was = doc.text
        const n = cut(text), body = text.slice(n)
        let same = 0
        while (same < at && same < body.length && was[same] === body[same]) same++
        base = text
        head = text.slice(0, n)
        const cursor = Math.max(0, Math.min(same < at ? at + body.length - was.length : at, body.length))
        if (!undoesOutside) { doc.reset(body, cursor); return }
        // Only what differs changes, as one step
        let from = 0, end = 0
        const most = Math.min(was.length, body.length)
        while (from < most && was[from] === body[from]) from++
        while (end < most - from && was[was.length - 1 - end] === body[body.length - 1 - end]) end++
        const gone = was.length - from - end, put = body.slice(from, body.length - end)
        if (gone || put) doc.edit((gone ? [[from, -gone]] : []).concat(put ? [[from, put]] : []), cursor, cursor, "outside")
    }
    function cut(text) { return split ? Math.max(0, Math.min(split(text), text.length)) : 0 }

    // The file changed (the app's watch read it again): its text now. Not while a save of ours runs: the file then
    // holds our own text, and the save's answer says what it wrote.
    function outside(text) {
        if (!open || saver.busy || text === base) return
        if (text === root.text) base = text            // the file has what the field has
        else if (!dirty) take(text)
        // Only the part the app shows changed (Notes' title, renamed): what is written here stays, to be saved under it
        else if (text.slice(cut(text)) === base.slice(cut(base))) { head = text.slice(0, cut(text)); base = text }
        // Saved now, with the change merged in by the command; a clash there is the conflict
        else if (merges) { if (!conflicted) flush() }
        else conflicted = true
    }

    // The open file has another name now (renamed or moved, here or elsewhere): id, and its text there. What is written
    // goes on in it, the cursor and ⌘Z as they were. headed(text) says how long the heading at a text's start is: a
    // rename changes that alone, so what is unsaved goes under the new one; any other change is a conflict. Not while
    // a save runs: its answer is about the old name (#4782).
    function follow(id, text, headed) {
        autosave.stop()
        const was = base, h = headed(was)
        let mine = root.text, differ = conflicted
        if (mine === was && !conflicted) mine = text
        else if (text !== was && !conflicted) {
            if (text.slice(headed(text)) === was.slice(h) && mine.slice(0, h) === was.slice(0, h))
                mine = text.slice(0, headed(text)) + mine.slice(h)
            else differ = true
        }
        const at = area.cursorPosition, n = cut(mine), body = mine.slice(n)
        fileId = id
        base = text
        conflicted = differ && mine !== text
        head = mine.slice(0, n)
        if (body !== doc.text) doc.reset(body, Math.min(at, body.length))
        if (mine !== text && !conflicted) autosave.restart()
    }

    MarkdownSaver {
        id: saver
        command: root.open ? root.fileCommand : root.command
        withBase: root.merges
        onSaved: (id, text, answer) => {
            if (id !== root.fileId) return
            // merges: the file has what changed meanwhile as well. Into the field when nothing was typed since; else
            // the next save (which typing has asked for) merges it from the text sent
            const merged = root.merges && answer && typeof answer.text === "string" && answer.text !== text
            if (merged && root.text === text) root.take(answer.text)
            else if (!merged) root.base = text
            else { root.base = text; autosave.restart() }
            root.saved(id, text, answer)
        }
        onConflict: (id, text) => {
            if (id !== root.fileId) { root.keepAside(id, text); return }      // no longer open: no one to settle it
            root.conflicted = true
            if (root.closing) root.aside()
        }
        onSetAside: (id, answer) => root.message("Not saved in " + root.fileName(id) + ": what you wrote is in " + answer.id, false)
        onFailed: (id, message, text) => {
            root.message(message, true)
            // Nowhere else by now (the file gone, say): tried once in a file of its own
            if (text !== null && (id !== root.fileId || root.closing)) root.keepAside(id, text)
        }
    }

    // The Markdown, drawn in the field; and its formats, whose keys go first
    MarkdownDoc {
        id: doc
        area: area
        c: root.c
        words: root.words
        tags: root.tagLinks
        numbers: root.numberLinks
        hideComments: root.hideComments
        imageUrl: src => images.url(src)
        imageSize: url => images.size(url)
        imagePaste: s => images.paste(s)
        tableSize: lines => tables.size(lines)
        // From doc.text itself, not root.dirty: this handler may run before root.text's binding has the change, and a
        // lone change from a saved text (one key, a draft accepted whole) then read dirty as false and never saved by
        // itself (#4158)
        onTextChanged: if (root.open && root.head + text !== root.base && !root.conflicted) autosave.restart()
    }
    MarkdownImages {
        id: images
        c: root.c
        doc: doc
        filePath: root.filePath
        dir: root.imageDir
        base: root.imageBase
        onMessage: (text, danger) => root.message(text, danger)
        // Where links are read from changed (another file): its pictures drawn anew
        onToBaseChanged: { forget(); redraw() }
    }
    MarkdownTables { id: tables; c: root.c; doc: doc; onLinkClicked: url => root.openLink(url) }
    MarkdownHelp { id: help; doc: doc; onMessage: (text, danger) => root.message(text, danger) }

    Timer { id: autosave; interval: root.saveDelay; onTriggered: root.flush() }
    // The pictures and tables drawn again at the text's new width, once it has settled
    Timer { id: rewidth; interval: 150; onTriggered: doc.tables.length ? tables.redraw() : images.redraw() }
    // A link ⌘-clicked: a #tag says so; only the schemes the reading view links (#4775): a file: or smb: address hides
    // behind its text
    function openLink(l) {
        if (l.startsWith("tag:")) root.tagClicked(l.slice(4))
        else if (l && Markdown.safeUrl(l)) Qt.openUrlExternally(l)
    }

    // fit: the text's height and the room under it, for the app's view to give the editor
    implicitHeight: fit ? area.y + area.implicitHeight + 8 : 0

    Flickable {
        id: flick
        TouchScroll { view: flick; enabled: !root.fit }      // fit: the app's view takes the touchpad
        anchors.fill: parent
        // No dragging with the mouse: a press and drag on the text doesn't move it (#4089). The wheel, the touchpad
        // (TouchScroll) and a finger on a touch screen still scroll.
        acceptedButtons: Qt.NoButton
        interactive: !root.fit
        clip: true
        contentHeight: area.y + area.height + 48
        boundsBehavior: Flickable.StopAtBounds

        // The cursor stays in sight as it moves or the text grows under it
        function follow(r) {
            const top = area.y + r.y, bottom = top + r.height
            if (root.fit) { root.caretMoved(top, bottom); return }
            if (top < contentY + 12) contentY = Math.max(0, top - 12)
            else if (bottom > contentY + height - 24) contentY = bottom - height + 24
        }

        // A click below the text puts the cursor at its end, as in any editor; not one on the header over it
        TapHandler {
            onTapped: ev => {
                if (top.item && area.mapFromItem(null, ev.scenePosition).y < 0) return
                area.forceActiveFocus(); area.cursorPosition = area.length
            }
        }

        Loader {
            id: top
            x: root.margin; y: root.topMargin
            width: area.width
            active: root.header !== null && root.open
            sourceComponent: root.header
        }

        TextEdit {
            id: area
            x: root.margin; y: top.item ? top.y + top.height + root.headerGap : root.topMargin
            width: Math.min(root.width - 2 * root.margin, root.maxWidth)
            height: root.fit ? implicitHeight : Math.max(implicitHeight, flick.height - 72)
            textFormat: TextEdit.RichText
            wrapMode: TextEdit.Wrap
            selectByMouse: true
            persistentSelection: true
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.body
            // The kit's selection colour, as every app's fields and Tasks' text: a see-through tint of the theme's
            // colour barely showed on some themes (#4093, #4001)
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            cursorDelegate: Rectangle { width: 2; color: root.c.primary; visible: area.cursorVisible }
            onCursorRectangleChanged: flick.follow(cursorRectangle)
            onCursorPositionChanged: doc.cursorMoved()
            // A selection gone with the cursor where it was (a click on its end): the cursor's line drawn as it is now
            onSelectedTextChanged: if (selectedText === "") doc.selectionEnded()
            onWidthChanged: rewidth.restart()
            // A change the field made itself (an input method's text), taken into the Markdown once it is done
            onTextChanged: if (!doc.rendering) Qt.callLater(doc.native)
            // ⌘ and a click opens a link (a plain click writes in it); a click on a task box ticks it
            TapHandler {
                acceptedModifiers: Qt.ControlModifier | Qt.MetaModifier
                onTapped: ev => root.openLink(area.linkAt(ev.position.x, ev.position.y))
            }
            TapHandler {
                acceptedModifiers: Qt.NoModifier
                onTapped: ev => doc.tapBox(ev.position.x, ev.position.y) || images.tap(ev.position.x, ev.position.y)
            }

            Keys.onPressed: e => {
                if (root.keyFilter && root.keyFilter(e)) { e.accepted = true; return }
                if (root.key(e)) { e.accepted = true; return }
                if (TextKeys.key(e, area)) return
                const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
                if (e.key === Qt.Key_Escape) root.done()
                // Said in the toast as well: it has mostly saved by itself already, and the bar's "Saved" wouldn't change
                else if (ctrl && e.key === Qt.Key_S) {
                    if (root.conflicted) root.keepMine()
                    else { root.flush(); root.message("Saved", false) }
                }
                else return
                e.accepted = true
            }
        }
    }

    // Pictures dropped from Files: put in where they are let go, a line marking the place as they are dragged
    DropArea {
        id: drop
        anchors.fill: parent
        enabled: root.open && root.filePath !== "" && !root.raw
        keys: ["text/uri-list"]
        property int at: -1
        function place(e) {
            const p = area.mapFromItem(drop, e.x, e.y)
            at = images.placeAt(p.x, p.y)
        }
        onEntered: e => place(e)
        onPositionChanged: e => place(e)
        onExited: at = -1
        onDropped: e => {
            const files = e.urls.map(u => images.decoded(u.toString().replace(/^file:\/\//, ""))).filter(p => p.startsWith("/"))
            const at = drop.at
            drop.at = -1
            if (!files.length) return
            e.acceptProposedAction()
            images.add(files, at)
        }
    }
    Rectangle {
        visible: drop.containsDrag && drop.at >= 0
        readonly property rect r: drop.at >= 0 ? root.rectAt(root.head.length + drop.at) : Qt.rect(0, 0, 0, 0)
        x: r.x - 1; y: r.y; width: 2; height: Math.max(r.height, 18)
        color: root.c.primary
    }

    Loader { anchors.fill: parent; active: root.overlay !== null && root.open; sourceComponent: root.overlay }

    // Over a selection: heading, bold, italic, code, link, lists and quote
    MarkdownFormatBar { id: formatBar; c: root.c; area: area; flick: flick; help: help; bounded: !root.fit }
}

import QtQuick
import Quickshell
import "ListEdit.js" as ListEdit
import "LiveMarkdown.js" as Live
import "MarkdownMarks.js" as Marks
import "Words.js" as Words

// The Markdown editor's text (MarkdownEditor.qml, #4092): the file's Markdown, which the TextEdit shows formatted
// (LiveMarkdown.js), its marks hidden but each character still at its own place. The Markdown here is what is saved;
// the TextEdit's own text is only its picture, drawn again from it after each change. So every change goes through
// here, as a change to the Markdown: typing, deleting, Enter, pasting, the help's formats (MarkdownHelp.qml), undo.
//
// The marks are hidden, so the keys work around them as a word processor's would (Marks.js has the rules): the cursor
// never stops inside a mark, ← → step over a hidden one as over nothing, ⌫ and ⌦ take the letter beside it and leave
// the mark (a pair whose text is gone goes with it), at a line's start ⌫ takes its heading or list mark first, and
// Enter inside **bold** closes it on the line and opens it again on the next.
//
// Its TextEdit-like API (text, cursorPosition, selectionStart, selectionEnd, select, insert, remove) is what the help
// uses. Undo is its own: a TextEdit's stack goes each time its text is set.
QtObject {
    id: root
    required property TextEdit area
    required property QtObject c
    property bool raw: false                    // the Markdown as it is, every mark shown (⌘⇧M)
    property int lineHeight: 135                // the lines' height in %, as Notes' reading view (AppText's lineHeight)
    property var words: []                      // a search's words, lower case: marked where they are (LiveMarkdown)
    property bool tags: false                   // each #tag a link "tag:NAME" (LiveMarkdown's opts.tags)
    property bool numbers: false                // each #123 a link "tag:123" (opts.numbers: Tasks' task numbers)
    property bool hideComments: false           // a comment line see-through but on the cursor's (LiveMarkdown)
    // Pictures in the text (#4141): a function (a path as the file has it) giving the address to read it from, or "" for
    // one not shown; null shows none (a picture is a link then). MarkdownImages has it.
    property var imageUrl: null
    property var imageSize: null                // a function (its address): its size as drawn, [w, h]
    // A paste: a function (the clipboard's text) that says true when it took it as pictures (MarkdownImages.paste)
    property var imagePaste: null
    // Tables drawn as tables (#5263): a function (a table's lines) giving its size as drawn, [w, h]; null shows them as
    // their Markdown. MarkdownTables has it.
    property var tableSize: null

    property string text: ""
    readonly property int cursorPosition: area.cursorPosition
    readonly property int selectionStart: area.selectionStart
    readonly property int selectionEnd: area.selectionEnd
    readonly property int length: text.length

    property var marks: Marks.make([], [])      // where the hidden marks are, as the last render put them
    property var images: []                     // the pictures, as the last render drew them: { from, to, src, url }
    property var tables: []                     // the tables, the same: { from, to, line, count, md, drawn }
    property var pending: null                  // an empty pair the cursor is in (⌘B with nothing selected): { at, mark }
    property bool rendering: false
    property bool moving: false                 // the cursor is being put somewhere by this, not the user
    property string shown: ""                   // the TextEdit's plain text as last drawn, for a change made in it (native)
    // The line the cursor was on as last drawn: a blank line shows there. Not moved while text is selected, so lines
    // don't open and close under a selection dragged back and forth over them (#5004)
    property int cursorLine: -1

    property var undos: []                      // each { text, anchor, cursor, kind } as it was before a step of that kind
    property var redos: []
    property string lastKind: ""                // the last step's kind ("type", "delete"): typing goes on in one step
    property int lastEnd: -1
    property double lastTime: 0
    // The step ⌘Z takes back next, or ⇧⌘Z makes again, is a change from elsewhere (kind "outside", #5131): an app may
    // take that back while the keys aren't in the text
    readonly property bool undoesOutside: undos.length > 0 && undos[undos.length - 1].kind === "outside"
    readonly property bool redoesOutside: redos.length > 0 && redos[redos.length - 1].kind === "outside"
    readonly property int keep: 200
    readonly property int pause: 1200           // ms: typing after a pause this long is a step of its own

    readonly property int writing: 500          // ms: changes from elsewhere this close are one write of the file

    onRawChanged: render(anchor(), area.cursorPosition)
    onCChanged: render(anchor(), area.cursorPosition)
    onWordsChanged: render(anchor(), area.cursorPosition)
    onTagsChanged: render(anchor(), area.cursorPosition)
    onHideCommentsChanged: render(anchor(), area.cursorPosition)
    onImageUrlChanged: render(anchor(), area.cursorPosition)

    // The selection's other end: where it started, the cursor the end that moves
    function anchor() { return area.cursorPosition === area.selectionStart ? area.selectionEnd : area.selectionStart }

    // A file read in or taken from elsewhere: no steps to undo before it
    function reset(t, cursor) {
        undos = []; redos = []; lastKind = ""; pending = null
        text = t
        render(cursor, cursor)
    }

    // The TextEdit drawn again from the Markdown, the selection put back
    function render(a, cur) {
        // As the page is made, another property may come before the look: which binding runs first isn't told, and one
        // more item on the page changed it (#6345). onCChanged draws it once the look is there
        if (!c) return
        rendering = true
        if (a === cur || cursorLine < 0 || cursorLine >= text.split("\n").length) cursorLine = lineOf(cur)
        let r = Live.render(text, c, { raw: raw, pending: pending, lineHeight: lineHeight, cursorLine: cursorLine,
                                         words: words, tags: tags, numbers: numbers, hideComments: hideComments,
                                         image: imageUrl ? { url: imageUrl, size: imageSize } : null,
                                         table: tableSize ? { size: tableSize } : null })
        // A selection held over the new text sent Qt looking for its places in the old one ("Position '-1' out of
        // range"): it is put back below anyway
        area.deselect()
        area.text = r.html
        // Every character at its place, or the picture would put the cursor in the wrong one: should a text ever not
        // come out so (something Qt's rich text reads its own way), it is shown as it is instead
        if (area.length !== text.length && !raw) {
            console.warn("MarkdownDoc: the formatted text's length isn't the Markdown's, shown as it is")
            r = Live.render(text, c, { raw: true })
            area.text = r.html
        }
        marks = Marks.make(r.runs, r.spans, r.atoms)
        images = r.atoms || []
        tables = r.tables || []
        shown = area.getText(0, area.length)
        moving = true
        const n = area.length
        a = Math.max(0, Math.min(a, n)); cur = Math.max(0, Math.min(cur, n))
        area.cursorPosition = a
        if (a !== cur) area.moveCursorSelection(cur, TextEdit.SelectCharacters)
        moving = false
        rendering = false
    }

    // The one way the Markdown changes: changes in order, each [at, text] (an insert) or [at, -n] (n characters taken),
    // then the selection anchor..cursor. kind: "type" and "delete" go on in the last step while the cursor does; any
    // other change is a step of its own, as each from elsewhere ("outside"); "none" takes no step (the empty pair dropped as the cursor leaves it)
    function edit(changes, a, cur, kind) {
        if (!changes.length && a === undefined) return
        let t = text
        for (const ch of changes) {
            if (typeof ch[1] === "string") t = t.slice(0, ch[0]) + ch[1] + t.slice(ch[0])
            else t = t.slice(0, ch[0]) + t.slice(ch[0] - ch[1])
        }
        if (cur === undefined) cur = a
        if (kind !== "none") step(kind || "", area.cursorPosition)
        lastEnd = cur
        text = t
        render(a, cur)
    }
    function step(kind, at) {
        const now = Date.now()
        // A program that writes a file in place empties it first, and both were read in: one step, or ⌘Z would stop at
        // the empty text and save it
        const goesOn = kind === "outside" ? kind === lastKind && now - lastTime < writing
                     : kind && kind === lastKind && at === lastEnd && now - lastTime < pause
        lastKind = kind; lastTime = now
        if (goesOn) return
        const u = undos.concat([{ text: text, anchor: anchor(), cursor: area.cursorPosition, kind: kind }])
        undos = u.length > keep ? u.slice(u.length - keep) : u
        redos = []
    }
    function undo() { travel(undos, redos, l => undos = l, l => redos = l) }
    function redo() { travel(redos, undos, l => redos = l, l => undos = l) }
    function travel(from, to, setFrom, setTo) {
        if (!from.length) return
        const s = from[from.length - 1]
        setFrom(from.slice(0, -1))
        setTo(to.concat([{ text: text, anchor: anchor(), cursor: area.cursorPosition, kind: s.kind }]))
        lastKind = ""; pending = null
        text = s.text
        render(s.anchor, s.cursor)
    }

    // The TextEdit-like part, for the help
    function select(a, b) { moving = true; area.select(a, b); moving = false }
    function insert(at, s) { edit([[at, s]], at + s.length) }
    function remove(a, b) { edit([[a, a - b]], a) }

    // Text typed or pasted over the selection, if any: its marks kept as Marks.cut has it
    function type(s, kind) {
        const from = area.selectionStart, to = area.selectionEnd
        pending = null                              // what is typed fills ⌘B's empty pair: a pair of its own now
        const cut = from < to ? Marks.cut(marks, text, from, to) : []
        const at = ListEdit.moved(cut, from)
        edit(cut.concat(s ? [[at, s]] : []), at + s.length, undefined, s.length === 1 && from === to ? kind || "type" : "")
    }

    // The cursor moved by the user (a click, ↑ ↓, Home): out of a hidden mark, to where the text goes on
    function cursorMoved() {
        if (rendering || moving) return
        const p = area.cursorPosition
        if (pending && p !== pending.at) dropPending()
        settleCursor()
        showLine()
    }
    // A blank line or a code fence takes room only with the cursor on it, a hidden comment shows only there, and a table
    // is its Markdown only there: drawn again as the cursor comes or goes, but not while text is selected: the drawn lines stay as they are until the
    // selection ends (#5004)
    function selectionEnded() { if (!rendering && !moving) showLine() }
    // A selection ending in a drawn table shows it as its Markdown at once, though: its rows past the first are hidden,
    // and selected unseen they would go with ⌫ (#5263)
    function showLine() {
        if (area.selectionStart !== area.selectionEnd) {
            const p = area.cursorPosition
            if (tables.some(t => t.drawn && p > t.from && p <= t.to)) { cursorLine = lineOf(p); render(anchor(), p) }
            return
        }
        const line = lineOf(area.cursorPosition)
        if (line !== cursorLine && (bare(line) || bare(cursorLine))) render(anchor(), area.cursorPosition)
    }
    function lineOf(p) { let n = 0; for (let i = text.indexOf("\n"); i >= 0 && i < p; i = text.indexOf("\n", i + 1)) n++; return n }
    function bare(n) {
        if (n < 0 || raw) return false
        const line = text.split("\n")[n]
        return line !== undefined && (!line.trim() || /^\s*(```|~~~)/.test(line) || (hideComments && /^\s*<!--.*-->\s*$/.test(line))
                                      || tables.some(t => n >= t.line && n < t.line + t.count))
    }
    // The cursor out of a hidden mark (Marks.settle): after the user moved it, or after deleting, which may leave it
    // at a mark's far end ("**ab** |c", ⌫: on after the b, bold)
    function settleCursor() {
        const p = area.cursorPosition
        if (area.selectionStart !== area.selectionEnd) return
        const q = Marks.settle(marks, text, p, pending)
        if (q === p) return
        moving = true; area.cursorPosition = q; moving = false
        if (lastEnd === p) lastEnd = q
    }
    // ⌘B with nothing selected left "****" for the cursor; left empty, it goes
    function dropPending() {
        const pd = pending
        pending = null
        const k = pd.mark.length
        if (text.slice(pd.at - k, pd.at + k) === pd.mark + pd.mark) {
            const p = area.cursorPosition
            edit([[pd.at - k, -2 * k]], p > pd.at ? p - 2 * k : p, undefined, "none")
        } else render(anchor(), area.cursorPosition)
    }

    // A change the TextEdit made itself (an input method's text, a middle click's paste): what changed found from the
    // cursor, which ends what was put in, and the text before it that stayed the same
    function native() {
        if (rendering) return
        const now = area.getText(0, area.length)
        // Nothing changed: Qt says so too as it loads a picture's room (MarkdownImages), which mustn't lose the selection
        if (now === shown) return
        const cur = area.cursorPosition
        const tail = Math.max(0, now.length - cur)
        const oldEnd = Math.max(0, shown.length - tail)
        let p = 0
        const most = Math.min(oldEnd, cur)
        while (p < most && shown[p] === now[p]) p++
        const put = now.slice(p, cur)
        step(put.length === 1 && oldEnd === p ? "type" : "", p)
        lastEnd = cur
        text = text.slice(0, p) + put + text.slice(oldEnd)
        render(cur, cur)
    }

    // The editing keys: true when one was taken here. The help (MarkdownHelp) has had them first.
    function key(e) {
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        const shift = e.modifiers & Qt.ShiftModifier
        const alt = e.modifiers & Qt.AltModifier
        const k = e.key
        const sel = area.selectionStart !== area.selectionEnd
        if ((k === Qt.Key_Left || k === Qt.Key_Right) && !ctrl && !alt) {
            const p = area.cursorPosition
            if (sel && !shift) { const q = k === Qt.Key_Left ? area.selectionStart : area.selectionEnd; moving = true; area.cursorPosition = q; moving = false; showLine(); return true }
            const q = k === Qt.Key_Left ? Marks.left(marks, text, p) : Marks.right(marks, text, p)
            moving = true
            if (shift) area.moveCursorSelection(q, TextEdit.SelectCharacters)
            else area.cursorPosition = q
            moving = false
            if (pending && q !== pending.at) dropPending()
            return true
        }
        if (k === Qt.Key_Backspace || k === Qt.Key_Delete) {
            // ⌘ alone (Meta: keyd and bindings.lua send ⌘⌫ so, TextKeys) to the line's start or end, ⌥ or Ctrl a word
            const meta = (e.modifiers & (Qt.AltModifier | Qt.ControlModifier | Qt.MetaModifier)) === Qt.MetaModifier
            if (alt || ctrl) return word(k === Qt.Key_Backspace ? -1 : 1, meta)
            if (sel) type("", "")
            else {
                const r = k === Qt.Key_Backspace ? Marks.backspace(marks, text, area.cursorPosition)
                                                 : Marks.del(marks, text, area.cursorPosition)
                if (r) edit(r.changes, r.cursor, undefined, "delete")
            }
            settleCursor()
            return true
        }
        if ((k === Qt.Key_Return || k === Qt.Key_Enter) && !ctrl && !alt) {
            if (sel) type("", "")
            const r = Marks.enter(marks, text, area.cursorPosition)
            edit(r.changes, r.cursor)
            return true
        }
        if (ctrl && !alt && (k === Qt.Key_V || (k === Qt.Key_Insert && shift))) { paste(); return true }
        if (!ctrl && shift && k === Qt.Key_Insert) { paste(); return true }
        if (ctrl && !alt && (k === Qt.Key_C || k === Qt.Key_Insert)) { copy(); return true }
        if (ctrl && !alt && k === Qt.Key_X) { if (sel) { copy(); type("", "") } return true }
        if (ctrl && shift && !alt && k === Qt.Key_M) { raw = !raw; return true }
        if (k === Qt.Key_Tab && !ctrl && !alt) { type("\t", ""); return true }
        if (ctrl || alt) return false
        if (e.text.length && e.text.charCodeAt(0) >= 32 && e.text.charCodeAt(0) !== 127) {
            type(e.text, /\s/.test(e.text) && !/\s/.test(text[area.cursorPosition - 1] || " ") ? "space" : "type")
            return true
        }
        return false
    }

    // ⌥⌫ ⌥⌦: the word before or after the cursor; ⌘⌫ ⌘⌦ (line) to the line's start or end. Its marks kept as with any deleting
    function word(dir, line) {
        if (area.selectionStart !== area.selectionEnd) { type("", ""); return true }
        const p = area.cursorPosition
        const to = line ? Words.lineEdge(text, p, dir) : Marks.word(text, p, dir)
        if (to === p) return true
        const changes = Marks.cut(marks, text, Math.min(p, to), Math.max(p, to))
        edit(changes, ListEdit.moved(changes, Math.min(p, to)), undefined, "")
        settleCursor()
        return true
    }

    // The Markdown copied, as it is in the file: pasted elsewhere it reads as it did here
    function copy() {
        const s = text.slice(area.selectionStart, area.selectionEnd)
        if (s) Quickshell.clipboardText = s
    }
    function paste() {
        const s = (Quickshell.clipboardText || "").replace(/\r\n?/g, "\n")
        if (imagePaste && imagePaste(s)) return
        if (s) type(s, "")
    }

    // The picture drawn at x, y in the field, or null
    function imageAt(x, y) {
        if (raw) return null
        for (const im of images) {
            const a = area.positionToRectangle(im.from), b = area.positionToRectangle(im.from + 1)
            // Its right edge where the place after it is, unless that went on to the next line (a picture as wide
            // as the text)
            if (y >= a.y && y <= a.y + a.height && x >= a.x && (b.y > a.y || x <= b.x)) return im
        }
        return null
    }

    // A click at x, y in the field: on a task item's box (left of its text, where Qt draws it), ticked or unticked
    function tapBox(x, y) {
        if (raw) return false
        const line = ListEdit.lineAt(text, area.positionAt(x, y))
        const it = ListEdit.item(line.text)
        if (!it || it.box === null) return false
        const r = area.positionToRectangle(line.start + it.content)
        if (x > r.x - 2 || x < r.x - 28 || y < r.y || y > r.y + r.height) return false
        const at = line.start + it.boxAt
        edit([[at, -1], [at, it.box === " " ? "x" : " "]], anchor(), area.cursorPosition)
        return true
    }
}

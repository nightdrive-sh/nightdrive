import QtQuick
import Quickshell
import "ListEdit.js" as ListEdit
import "MarkdownMarks.js" as Marks

// The Markdown editor's formats (MarkdownEditor.qml: Notes, Story): ⌘B and ⌘I make the selection bold and italic (or
// no longer), ⌘K a link, Ctrl+1 … Ctrl+6 the lines headings of that level and Ctrl+0 plain text again (the Ctrl key: ⌘ and a digit is
// Hyprland's workspace), Tab and ⇧Tab nest a list
// item and take it back; the floating bar over a selection (MarkdownFormatBar.qml) does those and lists, quotes and
// code. Each types the Markdown one would type (ListEdit.js has the rules), through the editor's text (MarkdownDoc),
// which shows it formatted: the file stays the Markdown it is. Each is one step of ⌘Z, which is the text's own.
QtObject {
    id: root
    required property QtObject doc
    signal message(string text, bool danger)

    // The editor's keys first come here: true when one was the help's
    function key(e) {
        const ctrl = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
        const shift = e.modifiers & Qt.ShiftModifier
        const alt = e.modifiers & Qt.AltModifier
        if (ctrl && !alt && e.key === Qt.Key_Z) { shift ? doc.redo() : doc.undo(); return true }
        if (ctrl && !alt && !shift && e.key === Qt.Key_Y) { doc.redo(); return true }
        if (ctrl && !alt && !shift && e.key === Qt.Key_B) return emphasis("**")
        if (ctrl && !alt && !shift && e.key === Qt.Key_I) return emphasis("_")
        if (ctrl && !alt && !shift && e.key === Qt.Key_K) return link()
        if (ctrl && !alt && !shift && e.key >= Qt.Key_0 && e.key <= Qt.Key_6) return heading(e.key - Qt.Key_0)
        if (ctrl || alt) return false
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) {
            const out = e.key === Qt.Key_Backtab || shift
            const from = doc.selectionStart, to = doc.selectionEnd, at = doc.cursorPosition
            const changes = ListEdit.shift(doc.text, from, to, out)
            if (!changes) return out        // ⇧Tab off a list does nothing, rather than move the keyboard elsewhere
            if (!changes.length) return true
            // The cursor or selection moves with its line's text
            const moved = p => p + changes.reduce((d, c) => d + (c[0] < p || (c[0] === p && typeof c[1] === "string") ? delta(c, p) : 0), 0)
            if (from === to) apply(changes, moved(at), moved(at))
            else apply(changes, moved(from), moved(to))
            return true
        }
        return false
    }

    // How far a change moves a place after it: an insert by its length, a removal by what it took before the place
    function delta(c, p) { return typeof c[1] === "string" ? c[1].length : -Math.min(-c[1], p - c[0]) }

    // ⌘B ⌘I: the selection; with none, the word the cursor is in; between words, an empty pair the cursor stays in
    // (hidden, so what is typed next is bold), which goes again if the cursor leaves it empty
    function emphasis(mark) {
        let from = doc.selectionStart, to = doc.selectionEnd
        if (from === to) {
            const w = wordAt(doc.text, from)
            if (w) { from = w[0]; to = w[1] }
        }
        if (from === to) {
            const r = ListEdit.emphasis(doc.text, from, to, mark)
            doc.pending = { at: r.select[0], mark: mark }
            apply(r.changes, r.select[0], r.select[1])
            return true
        }
        // Each line's text on its own, past its own marks ("# ", "- "): Markdown's bold ends at a line's end, and
        // around a heading's "#" it would be no heading. The last line first, so the places before stay as they are.
        const lines = []
        for (let at = from; at <= to;) {
            const end = Math.max(at, doc.text.indexOf("\n", at) < 0 ? doc.text.length : doc.text.indexOf("\n", at))
            const a = Math.max(at, Marks.visualStart(doc.marks, doc.text, at)), b = Math.min(to, end)
            if (doc.text.slice(a, b).trim()) lines.push([a, b])
            at = end + 1
        }
        if (!lines.length) return true
        let changes = []
        for (const l of lines.reverse()) changes = changes.concat(ListEdit.emphasis(doc.text, l[0], l[1], mark).changes)
        if (lines.length === 1) {
            const r = ListEdit.emphasis(doc.text, lines[0][0], lines[0][1], mark)
            apply(r.changes, r.select[0], r.select[1])
        } else apply(changes, ListEdit.moved(changes, from), ListEdit.moved(changes, to))
        return true
    }
    // The letters around p, or null
    function wordAt(text, p) {
        const isWord = ch => !!ch && (ch.toLowerCase() !== ch.toUpperCase() || /[0-9]/.test(ch))
        if (!isWord(text[p - 1]) && !isWord(text[p])) return null
        let a = p, b = p
        while (isWord(text[a - 1])) a--
        while (isWord(text[b])) b++
        return [a, b]
    }

    // Ctrl+1 … Ctrl+6 and Ctrl+0
    function heading(level) {
        const r = ListEdit.headingLevel(doc.text, doc.selectionStart, doc.selectionEnd, level)
        apply(r.changes, r.select[0], r.select[1])
        return true
    }

    // The floating bar's buttons (MarkdownFormatBar.qml), by name: the keys' bold, italic and link, and the line formats, whose
    // selection stays on the same text so the next press can go on from there (a heading smaller, a list off again)
    function format(kind) {
        const from = doc.selectionStart, to = doc.selectionEnd
        if (kind === "bold") return emphasis("**")
        if (kind === "italic") return emphasis("_")
        if (kind === "link") return link()
        const r = kind === "heading" ? ListEdit.heading(doc.text, from, to)
                : kind === "code" ? ListEdit.code(doc.text, from, to)
                : ListEdit.lines(doc.text, from, to, kind)
        apply(r.changes, r.select[0], r.select[1])
        return true
    }

    // ⌘K: to the address copied. The address isn't shown, so there is nowhere to type one: on a link, the copied one
    // takes its place, and with none copied the link goes (its text stays); elsewhere, without one copied, a word
    // of what to do.
    function link() {
        const clip = (Quickshell.clipboardText || "").trim()
        const url = /^(https?:\/\/|mailto:)\S+$/i.test(clip) ? clip : ""
        const from = doc.selectionStart, to = doc.selectionEnd
        const on = doc.marks.spans.find(s => doc.text[s.a] !== "*" && doc.text.slice(s.c, s.c + 2) === "](" && s.b <= from && to <= s.c)
        if (on) {
            if (url) apply([[on.c + 2, -(on.d - 1 - on.c - 2)], [on.c + 2, url]], from, to)
            else apply([[on.c, -(on.d - on.c)], [on.a, -(on.b - on.a)]], from - (on.b - on.a), to - (on.b - on.a))
            return true
        }
        if (!url) { message("Copy the address first, then ⌘K", false); return true }
        const r = ListEdit.link(doc.text, from, to, url)
        apply(r.changes, r.select[0], r.select[1])
        return true
    }

    // Changes in order, each [at, text] (an insert) or [at, -n] (n characters removed), as one step of undo
    function apply(changes, from, to) { doc.edit(changes, from, to) }
}

import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit as Kit

// What hypr/scripts/send-capture gathered from the window when ⌘⌃C was pressed, as a piece above Ask Claude's field
// (AskClaudePanel: askClaude attach DIR, #4441; it was the launcher's Send to Claude level till then).
// The part that goes by default: the files selected in a file manager, else text selected in the last minute in that
// window (PrimaryWatch.qml), else the clipboard's picture, else its text. Never on its own: a selection older than
// that, a screenshot, or clipboard text that looks like a password, a code or a card number (send-capture marks it); a
// password manager's copy isn't read at all. With meta's prefer "screenshot" (send-capture --shot: the start's About
// this window, #4945) the screenshot goes instead; without one, nothing goes by default. The rest is in the piece's menu (its ▾, or a right click: Instead), and
// when nothing goes by default that menu opens by itself over the field, Esc leaving the card without a piece.
// A part's kind is draft.py capture's: files | selection | clipboard | image | screenshot.
Item {
    id: cap
    required property var pieces        // the panel's Kit.ClaudePaste
    required property var cli           // its draft AppCli (ask-claude draft)
    required property var notice        // says what couldn't be attached
    required property var look          // Kit.AppLook, for the menu
    property Item anchorItem: null      // where the menu opens when there's no piece to open it on (the field)

    property string dir: ""
    property var meta: ({})
    property var sources: []            // what there is: ids from info, in their order
    property string source: ""          // the one the piece is; "" = none

    // Each part: its row's name and glyph, and its kind
    readonly property var info: ({
        files: { name: "The selected files", glyph: "files", kind: "files" },
        selection: { name: "The selected text", glyph: "text-cursor", kind: "selection" },
        oldselection: { name: "Text selected earlier", glyph: "text-cursor", kind: "selection" },
        image: { name: "The picture on the clipboard", glyph: "image", kind: "image" },
        clipboard: { name: "The text on the clipboard", glyph: "clipboard", kind: "clipboard" },
        secret: { name: "The text on the clipboard (it may be a password)", glyph: "key-round", kind: "clipboard" },
        screenshot: { name: "A screenshot of the window", glyph: "app-window", kind: "screenshot" } })

    FileView { id: metaFile; blockLoading: true; printErrors: false }
    FileView { id: textFile; blockLoading: true; printErrors: false }
    function read(name) { textFile.path = ""; textFile.path = dir + "/" + name; return textFile.text() }

    function load() {
        metaFile.path = ""; metaFile.path = dir + "/meta.json"
        try { meta = JSON.parse(metaFile.text()) } catch (e) { meta = {}; sources = []; source = ""; return }
        const files = meta.files > 0 ? read("files").split("\n").filter(f => f !== "") : []
        const primary = meta.primary > 0 ? read("primary.txt").trim() !== "" : false
        const clipText = meta.clip === "text" ? read("clipboard.txt").trim() !== "" : false
        const fresh = primary && PrimaryWatch.fresh(meta.addr)
        sources = [files.length ? "files" : "", fresh ? "selection" : "", meta.clip === "image" ? "image" : "",
                   clipText ? "clipboard" : "", !fresh && primary ? "oldselection" : "",
                   meta.clip === "secret" ? "secret" : "", meta.shot ? "screenshot" : ""].filter(x => x !== "")
        // Asked for the screenshot and there is none (grim failed): nothing goes on its own, the menu opens instead of
        // the clipboard slipping in under the window's name (review)
        source = meta.prefer === "screenshot" ? (meta.shot ? "screenshot" : "")
               : sources.find(x => x !== "oldselection" && x !== "secret" && x !== "screenshot") || ""
    }

    // The capture in dir as a piece: "ok", or "nothing" when it gathered nothing at all
    function attach(d) {
        dir = d
        load()
        if (source !== "") take(source, -1)
        else if (sources.length) menuLater.restart()
        return sources.length ? "ok" : "nothing"
    }
    // The part id as a piece: in place of piece i (Instead), or added (i < 0)
    function take(id, i) {
        cli.run(["capture", "--json", "--", dir, info[id].kind], (d, err) => {
            if (!d) { notice.show(err); return }
            const got = d.pasted.map(f => Object.assign({}, f, { menu: true }))
            source = id
            const at = i >= 0 && pieces.files[i] && pieces.files[i].menu ? i : -1
            if (at >= 0) { pieces.remove(at); pieces.files = pieces.files.slice(0, at).concat(got, pieces.files.slice(at)) }
            else pieces.take(got)
        })
    }
    // The other parts, as the menu's rows
    function others() {
        return sources.filter(x => x !== source).map(x => ({ id: x, text: info[x].name, glyph: info[x].glyph, section: "Instead" }))
    }
    // The menu over piece i (its ▾ or a right click: ClaudePaste.menuRequested), or over anchor with no piece yet (i < 0)
    function openMenu(i, anchor) {
        const rows = others()
        if (!rows.length) return
        menu.title = i < 0 ? "Nothing selected in " + (meta.title || meta.class || "the window") + ": attach" : ""
        menu.replacing = i
        menu.open(anchor, i < 0 ? rows.map(r => Object.assign({}, r, { section: "" })) : rows)
    }

    // The menu takes its anchor's place as it opens: the card is still growing then (Toast's 180 ms), and a menu opened
    // at once stood at the screen's top
    Timer { id: menuLater; interval: 300; onTriggered: cap.openMenu(-1, cap.anchorItem) }
    Kit.AppMenu {
        id: menu
        property int replacing: -1
        c: cap.look
        search: false
        onPicked: item => cap.take(item.id, replacing)
    }
}

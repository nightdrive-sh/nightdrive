import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit as Kit

// What hypr/scripts/send-capture gathered from a window, as a piece above Ask Claude's field (AskClaudePanel), two ways:
// - askClaude attach DIR (Launcher › Tools › Ask Claude about this window): the window's picture, under its title, and
//   nothing else by itself (#6104). Run again over the same window, the new picture takes the earlier piece's place;
//   another window's gets a piece of its own. With no picture nothing is attached: a notification says so, and the
//   menu of the other parts opens over the field, Esc leaving it without a piece.
// - askClaude offer DIR (Hyper Space, #5156): offered first (AskClaudeOffer shows it), attached only when taken (Tab or
//   a click): the files selected in a file manager, else text selected in the last minute in that window
//   (PrimaryWatch.qml), else the clipboard's picture. Clipboard text isn't offered: ⌘V pastes it.
// The other parts are in the ▾ of the offer or the piece (or a right click: Instead). Text on the clipboard that looks
// like a password, a code or a card number says so there (send-capture marks it); a password manager's copy isn't read.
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
    property bool offering: false       // an offer waits above the field (offer())
    property bool taking: false         // its part is on the way (draft.py): a second Tab or click mustn't take it twice
    // What the offer takes: one of the parts Hyper Space offers. With none of them there is no offer: a chip on every
    // open for the clipboard's text or the window's screenshot was noise; those are in the ▾, and the
    // screenshot is what About this window attaches (Launcher › Tools)
    readonly property string offered: offering ? sources.find(x => x === "files" || x === "selection" || x === "image") || "" : ""
    // Which window it is, for telling its pieces from another's: not the address, which a new window may get once this
    // one is closed
    readonly property string windowId: String(meta.id || meta.addr || "")
    readonly property string windowName: meta.title || meta.class || "the window"
    readonly property string offerText: offered === "files" ? (fileCount === 1 ? "Attach " + firstFile.replace(/^.*\//, "") : "Attach " + fileCount + " files")
        : offered === "selection" ? "Attach the selected text"
        : offered === "image" ? "Attach the picture on the clipboard" : ""
    readonly property string offerGlyph: offered !== "" ? info[offered].glyph : "paperclip"
    property int fileCount: 0
    property int lastKey: 0             // each piece's own: two may be the same file (dropped, and selected in Files)
    property string firstFile: ""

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
        try { meta = JSON.parse(metaFile.text()) } catch (e) { meta = {} }
        // The folder has one window's parts at a time: a piece from an earlier one has nothing left to change to
        if (pieces.files.some(f => f.menu && f.window !== windowId))
            pieces.files = pieces.files.map(f => f.menu && f.window !== windowId ? Object.assign({}, f, { menu: false }) : f)
        const files = meta.files > 0 ? read("files").split("\n").filter(f => f !== "") : []
        fileCount = files.length
        firstFile = files.length ? files[0] : ""
        const primary = meta.primary > 0 ? read("primary.txt").trim() !== "" : false
        const clipText = meta.clip === "text" ? read("clipboard.txt").trim() !== "" : false
        const fresh = primary && PrimaryWatch.fresh(meta.addr)
        sources = [files.length ? "files" : "", fresh ? "selection" : "", meta.clip === "image" ? "image" : "",
                   clipText ? "clipboard" : "", !fresh && primary ? "oldselection" : "",
                   meta.clip === "secret" ? "secret" : "", meta.shot ? "screenshot" : ""].filter(x => x !== "")
    }

    // The window's picture in dir as a piece: "ok", or "nothing" when it gathered nothing at all
    function attach(d) {
        dir = d
        offering = false
        load()
        menuLater.stop()
        if (meta.shot) take("screenshot", -1, true)
        else {
            notice.show("There is no picture of " + windowName + ".")
            if (sources.length) menuLater.restart()
        }
        return sources.length ? "ok" : "nothing"
    }
    // The capture in dir offered above the field, nothing taken yet: "ok", or "nothing" (no offer) when it gathered nothing
    function offer(d) {
        dir = d
        load()
        offering = sources.length > 0
        return offered !== "" ? "ok" : "nothing"
    }
    // The offer taken (Tab, a click): its part as a piece. false when there is none
    function takeOffer() {
        if (offered === "" || taking) return offered !== ""
        taking = true
        take(offered, -1)
        return true
    }
    // Gone unused: the card closed, and the next Hyper Space gathers again
    function dropOffer() { offering = false; taking = false }
    // The part id as a piece: in place of piece i (Instead), or added (i < 0). about: it is About this window's, and
    // takes the place of that window's earlier one; a piece keeps the mark when another part is chosen instead of it.
    // What you attached yourself (⌘V, a drop, +, Hyper Space's offer) has no mark, so it stays
    function take(id, i, about) {
        const win = windowId
        const old = i >= 0 ? pieces.files[i] : null
        const mark = about === true || (old && old.about === true)
        cli.run(["capture", "--json", "--", dir, info[id].kind], (d, err) => {
            taking = false
            if (!d) { notice.show(err); return }
            const got = d.pasted.map(f => Object.assign({}, f, { menu: win === windowId, window: win, part: id, about: mark, key: ++lastKey }))
            offering = false            // taken: the piece is there now, with its own ▾
            // By key, as the row may have changed meanwhile
            const gone = pieces.files.filter(f => about === true ? f.about && f.window === win : old && f.key === old.key)
            const at = gone.length ? pieces.files.indexOf(gone[0]) : -1
            for (const g of gone) pieces.remove(pieces.files.findIndex(f => f.key === g.key))
            if (at >= 0) { pieces.files = pieces.files.slice(0, at).concat(got, pieces.files.slice(at)); pieces.pasted() }
            else pieces.take(got)
        })
    }
    // The other parts than piece i's (or the offer's), as the menu's rows
    function others(i) {
        const own = i >= 0 && pieces.files[i] ? pieces.files[i].part : offered
        return sources.filter(x => x !== own).map(x => ({ id: x, text: info[x].name, glyph: info[x].glyph, section: "Instead" }))
    }
    // Whether piece i's other parts are still there: a gathering that never reached here (Hyper Space, closed at once)
    // may have put another window's in the folder, and they mustn't go under this one's name (review)
    function current(i) {
        load()
        if (pieces.files[i] && pieces.files[i].menu) return true
        notice.show("The other parts of that window are gone: another window has been read since.")
        return false
    }
    // The menu over piece i (its ▾ or a right click: ClaudePaste.menuRequested), or over anchor with no piece yet (i < 0)
    function openMenu(i, anchor) {
        if (i >= 0 && !current(i)) return
        const rows = others(i)
        if (!rows.length) return
        menu.title = i < 0 && !offering ? "No picture of " + windowName + ": attach instead" : ""
        menu.replacing = i
        menu.open(anchor, i < 0 ? rows.map(r => Object.assign({}, r, { section: "" })) : rows)
    }

    // The menu takes its anchor's place as it opens: the card is still laying itself out then, and a menu opened
    // at once stood at the screen's top
    Timer { id: menuLater; interval: 300; onTriggered: cap.openMenu(-1, cap.anchorItem) }
    Kit.AppMenu {
        id: menu
        property int replacing: -1
        c: cap.look
        search: false
        onPicked: item => { if (replacing < 0 || cap.current(replacing)) cap.take(item.id, replacing) }
    }
}

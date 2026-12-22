import QtQuick
import qs
import qs.kit
import "order.js" as Order
import "addresses.js" as Addresses
import "unsubscribe.js" as Unsub

// The open thread: its subject, then each message, its attachments in its header (Attachments.qml). Mail's reading pane, and a message window's.
Flickable {
    id: root
    // From the window it is in: the look, notmuch, and Mail's helpers (name, fullDate, rich, openPart …).
    required property QtObject c
    required property QtObject nm
    required property var app
    property var messages: []
    property int htmlMode: 0            // 0 text, 1 HTML on the dark page, 2 HTML on light paper
    signal cycleHtml()
    signal openBrowser()
    signal resumeDraft(string draftId)
    signal trashDraft(string draftId)
    // Buttons above the thread, for the mouse (the kit's AppBarButton, as Notes'): [{ id, icon, text, short, tip, keys, strong }];
    // a click sends act(id), strong lights the one Enter presses. Where they
    // don't all fit beside the view button, the short names show, and where those don't either, only the icons. Held
    // under the pointer, a button says what it does and its key (tip, keys).
    property var actions: []
    property var sortRule: null         // in one of your own folders: the rule that brought the thread there (RuleLine)
    signal stopSorting()
    signal act(string id)
    // Your notes (#5670): the message or note the keys are on, the field that has the keys (its NoteBook key; "": none),
    // and the keys given back to the window once it closes
    readonly property ThreadPick pick: ThreadPick { thread: root; app: root.app }
    property string noteKeys: ""
    signal noteAsked()
    signal noteFinished()
    signal source(var msg)              // a message's View Source
    function askNote(key) { noteKeys = key; noteAsked() }
    // Whether list still has the message a note is being written on. One read again by itself (a sync) that hasn't mustn't
    // replace the thread: the keys would go to the list in mid-word, and the rest of the words archive and trash
    function holds(list) { return noteKeys === "" || list.some(m => m.id === noteKeys.slice(noteKeys.indexOf(" ") + 1)) }
    function noteDone() { noteKeys = ""; noteFinished() }
    // The item of a message (its header or tile) or of a note, for reveal
    function placeOf(message, note) {
        const i = messages.findIndex(m => m.id === message), col = i < 0 ? null : msgs.itemAt(i)
        return !col ? null : note ? col.noteItem(note) : col.face
    }
    // item in sight, clear of the bar; one just made has its place once the columns are laid out
    function reveal(item) {
        if (!item) return
        for (let p = item.parent; p && p !== root.contentItem; p = p.parent) if (p.forceLayout) p.forceLayout()
        const y = item.mapToItem(root.contentItem, 0, 0).y, end = y + Math.min(item.height, height - barHeight - 24)
        cancelFlick()
        if (y < contentY + barHeight + 12) contentY = Math.max(0, y - barHeight - 12)
        else if (end > contentY + height - 24) contentY = end - height + 24
    }
    // In a window too narrow for the list beside it, the thread has the window to itself: a back button first in the bar
    property bool back: false
    signal goBack()
    // The window's top right corner is taken that far in: Claude's button (shell.qml, #5133). The bar ends before it
    property real corner: 0
    // The message's text is selected with the mouse but never takes the keyboard (activeFocusOnPress: false): with the
    // focus in a TextEdit the window's keys (the list's arrows, shortcuts, Esc) stopped working until a click on the list.
    // So the window's key handler copies the selection on ⌘C (copy()), persistentSelection shows it without the focus,
    // and one selection shows at a time.
    property var selecting: null
    function selected(t) {
        if (t.selectedText === "") return
        if (selecting && selecting !== t) selecting.deselect()
        selecting = t
    }
    function copy() { if (selecting && selecting.selectedText) selecting.copy() }
    // The copy key, for the key handlers: Hyprland sends ⌘C as Ctrl+Insert (bindings.lua, copy in every app), which a
    // TextEdit with the focus took as its own, so the window has to hear it too (StandardKey.Copy); Ctrl+C and Meta+C as well
    function isCopy(e) { return e.matches(StandardKey.Copy) || (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) && e.key === Qt.Key_C }
    // Light paper for HTML as sent: senders pick their colours for a white page, whatever the desktop's theme
    readonly property color paperBg: "#f4f1f6"
    readonly property color paperText: "#1d1a21"
    // Selected text on the paper: the theme's colour, as the kit's textSel, but light under the sender's dark text
    readonly property color paperSelection: Qt.tint(paperBg, Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.35))
    // Long threads: from foldFrom messages on, every message but the newest (and a draft) shows folded, a thin tile of
    // sender, snippet and time (FoldedMessage.qml), so the thread reads as a stack above the newest one, open (#4413). A
    // click opens a tile in place and a click on its header folds it again; several may be open. An unread one folds
    // too, with a dot: SeenOnShow marks it read as the thread shows anyway. A message's quoted history (an Outlook reply's earlier messages, a
    // Gmail quote) folds behind a row under its own text (MessageBody.qml, quotes.js, #5359); a click or `.` opens it.
    readonly property int foldFrom: 3
    property var unfolded: ({})         // message ids opened by a click
    property var quotesShown: ({})      // message ids whose quoted history shows
    // The same thread read again (a reply in it sent: shell.qml's refresh) keeps the messages opened; another starts anew
    property string shownThread: ""
    onMessagesChanged: {
        const first = messages.length ? messages[0].id : ""
        if (first !== shownThread) {
            unfolded = ({}); quotesShown = ({}); pick.clear()
        }
        shownThread = first
        pick.settle()
        // A field with the keys went with the last thread (NoteBook keeps its text): they go back to the window, and
        // the thread on show again doesn't take them, or j k through the list would stop there
        if (!holds(messages)) noteDone()
        loadUnsubscribes()
    }
    // A newsletter's unsubscribe link, by message id (lib/unsubscribe.py, #2393): read for the whole thread in one go
    // when it opens, as notmuch's JSON hasn't the List-Unsubscribe header. A late answer for an earlier thread only
    // adds ids this one hasn't.
    property var unsubscribes: ({})
    function loadUnsubscribes() {
        unsubscribes = ({})
        const ids = messages.filter(m => !m.draft).map(m => m.id)
        if (!ids.length) return
        nm.nightmail(["unsubscribe"].concat(ids), t => {
            let r
            try { r = JSON.parse(t) } catch (e) { return }
            if (r.links) unsubscribes = Object.assign({}, unsubscribes, r.links)
        })
    }
    // The newest one's link is a button in the bar, after the thread's own (#4111): in sight as the newsletter opens,
    // without looking for it in a header or at the end of a long text. Its header shows it only when the bar has no
    // room for it (unsubInBar).
    readonly property var unsubLink: Unsub.pick(messages, unsubscribes)
    readonly property var barActions: actions.length ? actions.concat(Unsub.action(unsubLink)) : []
    readonly property bool unsubInBar: unsubLink !== null && bar.visible && (!bar.compact || barActions.length - 1 < bar.fits)
    function barAct(id) { if (id === "unsubscribe") { if (unsubLink) openLink(unsubLink.url) } else act(id) }
    // The newest message received or sent stays open, also when a draft written later comes after it
    readonly property int newest: Order.newest(messages)
    function foldable(m, i) { return messages.length >= foldFrom && i < messages.length - 1 && i !== newest && !m.draft }
    function folded(m, i) { return foldable(m, i) && !unfolded[m.id] }
    // A link in a message opens on the web, or as a new message (mailto:). Any other kind (file:, smb:, an app's own)
    // would open something on this computer at a stranger's word, so it doesn't open at all.
    function openLink(link) {
        link = link.trim()
        if (/^https?:\/\//i.test(link)) Qt.openUrlExternally(link)
        else if (/^mailto:/i.test(link)) app.compose("new", null, app.mailtoFields(link))
        else app.say("Only web and email links open from a message")
    }
    // Who takes part, under the subject (Jari 4.12.): everyone the messages came from or went to, in the order they
    // first appear, each once, and how many messages there are
    function participants() {
        const seen = {}, names = []
        for (const m of messages) {
            for (const p of Addresses.split([m.from, m.to, m.cc].filter(x => x).join(", "))) {
                const k = (p.address || p.name).toLowerCase()
                if (k === "" || seen[k]) continue
                seen[k] = true
                names.push(p.name)
            }
        }
        const shown = names.length <= 5 ? names.join(", ") : names.slice(0, 4).join(", ") + " and " + (names.length - 4) + " more"
        return shown + " · " + messages.length + " messages"
    }
    function toggle(m) { const u = Object.assign({}, unfolded); u[m.id] = !u[m.id]; unfolded = u }
    function showQuote(m, on) { const q = Object.assign({}, quotesShown); q[m.id] = on; quotesShown = q }
    // `.`: every open message's quoted history shown, or (all shown) hidden again
    function toggleQuotes() {
        const cut = messages.filter((m, i) => !folded(m, i) && (m.textCut || m.htmlCut))
        const on = cut.some(m => !quotesShown[m.id]), q = Object.assign({}, quotesShown)
        for (const m of cut) q[m.id] = on
        quotesShown = q
    }
    function linkAt(view, pos, msg) { if (!linkMenu.at(view, pos)) messageMenu.message(view, pos, msg) }
    // What the message itself says, on one line, for a folded one: its own lines up to the signature, without quotes,
    // so a greeting alone ("Moikka Jari,") doesn't stand for the whole message
    function snippet(m, i) {
        const lines = (m.textCut ? m.textCut.own : m.body).split("\n")
        const sig = lines.findIndex(l => /^-- ?$/.test(l))
        return lines.slice(0, sig < 0 ? lines.length : sig).filter(l => !/^\s*>/.test(l)).join(" ")
                    .replace(/\s+/g, " ").trim().slice(0, 300)
    }
    clip: true
    contentHeight: page.implicitHeight + 96
    boundsBehavior: Flickable.StopAtBounds
    // A mouse drag selects a message's text instead of dragging the page; the wheel and the touchpad still scroll
    acceptedButtons: Qt.NoButton
    TouchScroll { view: root }
    OutDrag { id: outDrag; c: root.c }
    AttachmentDrag { id: fileDrag; c: root.c; nm: root.nm }
    AttachmentMenu { id: fileMenu; c: root.c; nm: root.nm; app: root.app }
    // A right click on the sender or a recipient: copy the address, write to it (#4412)
    AddressMenu { id: addressMenu; c: root.c; app: root.app }
    MessageMenu { id: messageMenu; c: root.c; thread: root }
    // The buttons measured with their names and short names, to see which fit left of the view button
    Row {
        id: fullBar
        visible: false
        spacing: 2
        Repeater { model: root.barActions; delegate: AppBarButton { required property var modelData; large: true; c: root.c; glyph: modelData.icon; label: modelData.text } }
    }
    Row {
        id: shortBar
        visible: false
        spacing: 2
        Repeater { model: root.barActions; delegate: AppBarButton { required property var modelData; large: true; c: root.c; glyph: modelData.icon; label: modelData.short || modelData.text } }
    }
    // The short names with Unsubscribe as its glyph alone (its tip says it), before every name gives way to it
    Row {
        id: leanBar
        visible: false
        spacing: 2
        Repeater { model: root.barActions; delegate: AppBarButton { required property var modelData; large: true; c: root.c; glyph: modelData.icon; label: modelData.short || modelData.text; compact: modelData.id === "unsubscribe" } }
    }
    Row {
        id: iconBar
        visible: false
        spacing: 2
        Repeater { model: root.barActions; delegate: AppBarButton { required property var modelData; large: true; c: root.c; glyph: modelData.icon; compact: true } }
    }
    // The buttons stay at the top while the thread scrolls under them, on a solid band of the page's colour, level with
    // the folders' logo and the search (app.barTop), large as Notes' and with no line under them (#3977)
    readonly property int barHeight: app.barTop + 36 + 8
    FontMetrics { id: subjectFont; font.family: c.font; font.pixelSize: c.titleSize; font.weight: Theme.weight.demibold }
    readonly property real subjectCapTop: subjectFont.ascent + subjectFont.tightBoundingRect("T").y
    Rectangle {
        z: 1
        visible: bar.visible || viewButton.visible || root.back
        y: root.contentY
        width: root.width; height: root.barHeight
        // Only while the thread is scrolled under it, with its line then: at the top there is nothing to cover, and a
        // solid band and line read as a header the other apps no longer have (#3977)
        color: root.contentY > 0 ? c.solid : "transparent"
        TapHandler {}                   // a click on the band doesn't reach the text under it
        Rectangle { visible: root.contentY > 0; anchors.bottom: parent.bottom; width: parent.width; height: 1; color: c.divider }
    }
    Row {
        id: bar
        z: 2                            // the tips lie over the thread
        visible: root.messages.length > 0 && root.barActions.length > 0
        // Where it may start: after the back button, if there is one; in one pane the buttons are centred from there on
        // At the pane's indent as Notes' bar (#3977): from the centred page's edge New message left no room for the names
        readonly property real start: root.back ? backButton.x + backButton.width + 6 : c.pad + 6
        readonly property real end: viewButton.visible ? browserButton.x - 12 : newButton.visible ? newButton.x - 12 : root.back ? root.width - root.corner - 12 : page.x + page.width
        readonly property real room: end - start
        readonly property bool full: fullBar.implicitWidth <= room
        readonly property bool lean: !full && shortBar.implicitWidth > room
        readonly property bool compact: lean && leanBar.implicitWidth > room
        // Narrower still: the view button drops its key, then the last buttons give way (their keys still work)
        readonly property int fits: Math.floor((room + spacing) / (iconBar.implicitWidth / root.barActions.length + spacing))
        x: root.back ? Math.max(start, Math.min((root.width - width) / 2, end - width)) : start
        y: root.contentY + app.barTop
        spacing: 2
        Repeater {
            model: root.barActions
            delegate: AppBarButton {
                required property var modelData
                required property int index
                large: true
                visible: !bar.compact || index < bar.fits
                c: root.c
                glyph: modelData.icon; label: bar.full ? modelData.text : modelData.short || modelData.text
                compact: bar.compact || bar.lean && modelData.id === "unsubscribe"
                strong: !!modelData.strong
                tip: modelData.tip || ""; keys: modelData.keys || ""
                // The last one, at the window's edge when there is no view button, keeps its tip inside the window
                tipAlign: !viewButton.visible && index === root.barActions.length - 1 ? "right" : "left"
                onClicked: root.barAct(modelData.id)
            }
        }
    }
    // A finger's size, as the only way back to the list for the mouse
    AppIconButton {
        id: backButton
        visible: root.back
        z: 2
        x: 9; y: root.contentY + app.barTop - 2
        implicitWidth: 40; implicitHeight: 40; radius: 8
        c: root.c
        glyph: "arrow-left"; glyphSize: 17
        tip: "Back to the list"; keys: "Esc"
        onClicked: root.goBack()
    }
    // Plain text first; the HTML version is a press away when the message has one.
    Rectangle {
        id: viewButton
        visible: root.messages.some(m => m.html !== "")
        z: 2
        // Beside New message; without it over the page's right edge
        readonly property real edge: newButton.visible ? newButton.x - 12 : Math.min(page.x + page.width + 12, root.width - root.corner - 12)
        x: edge - width
        y: root.contentY + app.barTop
        implicitWidth: viewRow.implicitWidth + 24
        implicitHeight: 36
        radius: 18
        color: vh.hovered ? c.hover : "transparent"
        HoverHandler { id: vh; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.cycleHtml() }
        Row {
            id: viewRow
            anchors.centerIn: parent
            // The key a size smaller than the shared KeyCap's (scaled: its box is fixed), its gap to the text kept
            spacing: 6
            KeyCap {
                id: viewKey
                scale: 0.8
                anchors.verticalCenter: parent.verticalCenter; c: root.c; keys: "t"; tint: c.dim
                visible: iconBar.implicitWidth + 12 + browserButton.width + 2 + implicitWidth + viewRow.spacing + viewText.implicitWidth + 24
                         <= viewButton.edge - bar.start   // start, not x: x follows the width in one pane
            }
            Text { id: viewText; anchors.verticalCenter: parent.verticalCenter; text: ["Text", "HTML, dark", "HTML as sent"][root.htmlMode]; color: c.dim; font.family: c.font; font.pixelSize: Theme.size.text }
        }
    }
    // The HTML as sent, in the browser: tables and pictures sent with it as the sender laid them out, still with
    // nothing loaded from the network
    AppIconButton {
        id: browserButton
        visible: viewButton.visible
        z: 2
        x: viewButton.x - width - 2
        y: root.contentY + app.barTop
        implicitWidth: 36; implicitHeight: 36; radius: 18
        c: root.c
        glyph: "external-link"; glyphSize: 16
        tip: "Open in the browser"; keys: "⇧H"
        onClicked: root.openBrowser()
    }
    // A new message at the window's top right, as Notes' New note and Tasks' New task (#3977); one pane has the keys
    AppButton {
        id: newButton
        visible: !root.back
        z: 2
        x: root.width - width - (root.corner || c.pad + 16); y: root.contentY + app.barTop
        c: root.c; large: true; glyph: "plus"; label: "New message"; tip: "Write a new message"; keys: "⌘N"
        onClicked: app.compose("new")
    }
    Column {
        id: page
        // Its left edge under the bar's first glyph (the button's 12 px in, and the glyph's own edge), not in the middle of
        // the pane (#5133); in one pane, where the bar starts with the way back, in the middle
        readonly property real edge: bar.start + 14
        width: Math.max(240, Math.min(640, root.back ? root.width - 80 : root.width - edge - 40))
        x: root.back ? Math.max(24, (root.width - width) / 2) : edge
        // The subject's capitals 11 px under the list's first row, where Tasks' task page has its title (#3977)
        y: Math.round(app.rowsTop + 11 - subjectCapTop)
        // The gaps are the messages' own, so folded ones lie close together
        spacing: 0
        // The headers are plain text: with a tag in them Qt would read them as HTML and load an <img> past the body's
        // blocked images (the body alone is HTML, from app.rich and safeHtml). The subject is selected and copied as
        // the text is (#3611).
        TextEdit {
            textFormat: TextEdit.PlainText
            width: parent.width
            // Closer to the participants' line under it, when there is one
            bottomPadding: participantsLine.visible ? 4 : 12
            visible: root.messages.length > 0
            text: root.messages.length ? root.messages[0].subject : ""
            wrapMode: TextEdit.Wrap
            readOnly: true
            selectByMouse: true
            activeFocusOnPress: false
            persistentSelection: true
            onSelectedTextChanged: root.selected(this)
            selectionColor: c.textSel; selectedTextColor: c.textSelText
            font.family: c.font; font.pixelSize: c.titleSize; font.weight: Theme.weight.demibold; font.letterSpacing: -0.4
            color: c.title
            HoverHandler { cursorShape: Qt.IBeamCursor }
        }
        // A thread's people and its length, small and grey under the subject, with room under it before the tiles
        Text {
            id: participantsLine
            visible: root.messages.length > 1
            textFormat: Text.PlainText
            width: parent.width
            bottomPadding: 22
            elide: Text.ElideRight
            text: visible ? root.participants() : ""
            color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
        }
        RuleLine { c: root.c; rule: root.sortRule; onStop: root.stopSorting() }
        Repeater {
            id: msgs
            model: root.messages
            delegate: Column {
                id: msgCol
                required property var modelData
                required property int index
                readonly property bool isFolded: root.folded(modelData, index)
                readonly property bool isPicked: root.pick.on(modelData.id, "")
                readonly property Item face: isFolded ? tile : head
                function noteItem(note) { return notes.itemOf(note) }
                width: page.width
                spacing: isFolded ? 0 : 28
                // An open message after a folded one gets its gap above
                Item { visible: !msgCol.isFolded && msgCol.index > 0 && root.folded(root.messages[msgCol.index - 1], msgCol.index - 1); width: 1; height: 4 }
                // Folded: a thin tile, a click opens it
                FoldedMessage {
                    id: tile
                    visible: msgCol.isFolded
                    picked: msgCol.isPicked
                    onMenu: pos => messageMenu.message(tile, pos, msgCol.modelData)
                    width: parent.width; height: visible ? implicitHeight : 0
                    c: root.c
                    sender: app.name(msgCol.modelData.from)
                    snippet: msgCol.isFolded ? root.snippet(msgCol.modelData, msgCol.index) : ""
                    time: app.when(msgCol.modelData.timestamp)
                    unread: msgCol.modelData.tags.indexOf("unread") >= 0
                    onOpen: root.toggle(msgCol.modelData)
                }
                Item {
                    id: head
                    visible: !msgCol.isFolded
                    // In a narrow pane the date goes under the address instead of beside the name.
                    readonly property bool wide: width >= 520
                    width: parent.width; height: hdr.implicitHeight + 28
                    // Dragged, the message goes out as a line Claude reads it by (OutDrag.qml, #3611): into a
                    // terminal, or any app that takes text. The chip is made as it is pressed, ready for the drag.
                    PointHandler { onActiveChanged: if (active) outDrag.prepare(msgCol.modelData.subject, false) }
                    // An earlier message opened from its tile folds again with a click on its header (#4413); the left
                    // button only, so a right click on an address keeps its own menu
                    readonly property bool canFold: root.foldable(msgCol.modelData, msgCol.index)
                    HoverHandler { enabled: head.canFold; cursorShape: Qt.PointingHandCursor }
                    TapHandler { enabled: head.canFold; acceptedButtons: Qt.LeftButton; onTapped: root.toggle(msgCol.modelData) }
                    // Not over the menu of what lies under the pointer (an address, an attachment), which comes first
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        onTapped: point => {
                            const pos = Qt.point(point.position.x, point.position.y)
                            Qt.callLater(() => { if (!addressMenu.shown && !fileMenu.shown) messageMenu.message(head, pos, msgCol.modelData) })
                        }
                    }
                    Rectangle { visible: msgCol.isPicked; x: -14; width: 3; height: hdr.implicitHeight; radius: 2; color: c.primary }
                    DragHandler {
                        target: null
                        grabPermissions: PointerHandler.TakeOverForbidden
                        cursorShape: Qt.ClosedHandCursor
                        onActiveChanged: active ? outDrag.message(head, msgCol.modelData, app.name(msgCol.modelData.from))
                                                : outDrag.release(head)
                    }
                    Column {
                        id: hdr
                        width: parent.width
                        spacing: 4
                        Item {
                            width: parent.width; height: sender.implicitHeight
                            Text {
                                id: sender
                                textFormat: Text.PlainText
                                anchors.left: parent.left
                                anchors.right: head.wide ? sideDate.left : moreButton.left
                                anchors.rightMargin: head.wide ? 24 : 0
                                elide: Text.ElideRight
                                text: app.name(modelData.from); color: c.accent; font.family: c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
                                TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => addressMenu.show(sender, point.position, [fromLine.person]) }
                            }
                            Text {
                                id: sideDate
                                visible: head.wide
                                anchors.right: moreButton.left; anchors.rightMargin: 8; anchors.baseline: sender.baseline
                                text: app.fullDate(modelData.timestamp); color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
                            }
                            AppIconButton {
                                id: moreButton
                                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                                implicitWidth: 24; implicitHeight: 22
                                c: root.c; glyph: "ellipsis"; glyphSize: 14; glyphColor: c.faint
                                tip: "Add a note, view source"; tipAlign: "right"
                                onClicked: messageMenu.message(moreButton, Qt.point(0, moreButton.height + 4), msgCol.modelData)
                            }
                        }
                        // The address, and with Nightdrive Contacts the sender's card: opened, or made (Add to contacts)
                        Item {
                            id: fromLine
                            readonly property string addr: app.address(modelData.from) || modelData.from.trim()
                            readonly property bool known: app.book.known(addr)
                            readonly property var person: ({ name: app.name(modelData.from), address: addr })
                            width: parent.width; height: addrText.implicitHeight
                            Text {
                                id: addrText
                                textFormat: Text.PlainText
                                width: Math.min(implicitWidth, parent.width - (bookButton.visible ? bookButton.width + 6 : 0))
                                elide: Text.ElideRight
                                text: app.address(modelData.from); color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
                                TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => addressMenu.show(addrText, point.position, [fromLine.person]) }
                            }
                            AppIconButton {
                                id: bookButton
                                visible: app.book.available && fromLine.addr.indexOf("@") > 0
                                anchors.left: addrText.right; anchors.leftMargin: 6; anchors.verticalCenter: addrText.verticalCenter
                                implicitWidth: 22; implicitHeight: 22
                                c: root.c
                                glyph: fromLine.known ? "contact" : "user-plus"; glyphSize: 13; glyphColor: c.faint
                                tip: fromLine.known ? "Open in Contacts" : "Add to contacts"
                                onClicked: fromLine.known ? app.book.show(fromLine.addr) : app.book.add(app.name(modelData.from), fromLine.addr)
                            }
                        }
                        Text {
                            visible: !head.wide
                            width: parent.width; elide: Text.ElideRight
                            text: app.fullDate(modelData.timestamp); color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
                        }
                        // Who it went to, short; a click opens each line (#3716)
                        Item { visible: toLine.visible; width: 1; height: 2 }
                        Recipients { id: toLine; width: parent.width; c: root.c; app: root.app; menu: addressMenu; label: "To"; list: modelData.to }
                        Recipients { width: parent.width; c: root.c; app: root.app; menu: addressMenu; label: "Cc"; list: modelData.cc }
                        Recipients { width: parent.width; c: root.c; app: root.app; menu: addressMenu; label: "Bcc"; list: modelData.bcc }
                        // The attachments last in the header, in sight as the message opens, a little apart from
                        // the address above them
                        Item { visible: attachments.visible; width: 1; height: 8 }
                        Attachments {
                            id: attachments; width: parent.width; c: root.c; app: root.app; msg: modelData; drag: fileDrag; menu: fileMenu
                            unsubscribe: root.unsubInBar ? null : root.unsubscribes[modelData.id] || null; openLink: root.openLink
                        }
                        // A calendar invitation in it, with Nightdrive Calendar: what, when, and Add to calendar
                        Item { visible: invitation.visible; width: 1; height: 8 }
                        Invitation { id: invitation; width: parent.width; c: root.c; app: root.app; msg: modelData }
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: c.line }
                }
                // Its text, the quoted history folded under it (MessageBody.qml, #5359)
                MessageBody {
                    visible: !msgCol.isFolded
                    width: parent.width
                    c: root.c; app: root.app; thread: root; msg: msgCol.modelData
                }
                // A draft is written on in the writing window; one with a twin says so (#3625)
                DraftBar {
                    visible: !msgCol.isFolded && modelData.draft
                    c: root.c; app: root.app; msg: modelData; messages: root.messages
                    onResume: root.resumeDraft(modelData.id)
                    onTrash: root.trashDraft(modelData.id)
                }
                // Your notes on it (#5670), after its text or under its tile
                ThreadNotes {
                    id: notes
                    width: parent.width
                    bottomPadding: msgCol.isFolded ? 6 : 0
                    c: root.c; app: root.app; thread: root; msg: msgCol.modelData; menu: messageMenu
                }
                Item { visible: !msgCol.isFolded; width: 1; height: 56 }
            }
        }
    }
    // A right click on a link: Open, Copy URL (#4058)
    AppLinkMenu { id: linkMenu; c: root.c; openLink: root.openLink; onCopied: root.app.say("Copied") }
    Text {
        visible: root.messages.length === 0
        anchors.centerIn: parent
        text: "No message selected"; color: c.faint; font.family: c.font; font.pixelSize: Theme.size.small
    }
}

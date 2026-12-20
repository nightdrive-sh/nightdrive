import QtQuick
import QtQuick.Layouts
import Quickshell
import qs
import qs.kit
import "Lines.js" as Lines
import "Found.js" as Found
import "Running.js" as Running
import "People.js" as People

// The conversation open (#5147): a channel or one person. Its name and what it is about at the top, the lines under it
// (Lines.js: days, where the user left off, runs, joins folded), and the field to write in. With one person: a quiet
// word at the top that it isn't end-to-end encrypted, and, while they aren't here, plainly that a message wouldn't
// reach them. The top right corner stays free for Claude's robot, as in every app.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property QtObject chat
    property bool peopleShown: false
    property bool onePane: false
    property var linkMenu: null
    readonly property alias field: composer
    readonly property alias nameCard: nameCard
    property alias infoOpen: info.open
    signal back()                          // one pane: ← to the sidebar
    signal peopleToggled()
    signal nickClicked(Item anchor, string nick)
    signal more(Item anchor)
    signal help()                          // /help typed: the key sheet, where the commands are (#5205)
    signal invite()                        // the channel's details' Invite someone…
    function editTopic() { info.editTopic() }

    readonly property var ch: store.channel
    readonly property var person: store.conversation
    readonly property string id: store.picked
    readonly property bool bubbles: person !== null && store.personLook === "bubbles"
    // The lines drawn, made anew only when this conversation's own lines change. The list keeps the rows it has by their
    // keys (Lines.js, ScriptModel's objectProp): a line coming adds its row or grows the last one, and the rows on
    // screen stay where they are. A new array as the model built every row anew and put the view back by contentY,
    // which landed elsewhere among rows not laid out yet: a burst made the conversation hop (#5279)
    property var lines: []
    property int shownCount: -1
    property string shownId: ""
    property string shownNick: ""
    property var shownFirst: null       // the oldest message drawn: another before it is an older page (#5234)
    property bool settled: false        // placed where the user left off: only then does the top load older lines
    property bool placing: false        // new lines given to the list put it at its top until placed: no load then
    function rebuild() {
        const msgs = chat.messages(id)
        // One's name on the network (another one given there, /nick) changes which lines name the user: drawn anew
        const nick = chat.me + "|" + (ch && chat.nickOn && chat.nickOn(ch.network) ? chat.nickOn(ch.network).nick : "")
        if (id === shownId && msgs.length === shownCount && nick === shownNick) return
        shownNick = nick
        const same = id === shownId
        // The history came after the conversation opened: placed where the user left off, as on opening
        const first = same && shownCount === 0 && msgs.length > 0
        // At the end, or the user's own line just sent, or what is wrong with it (#5202): the end, to see it
        const last = msgs.length ? msgs[msgs.length - 1] : null
        const end = pinned || atEnd() || !!last && (last.from === chat.me || !!last.answer)
        // An older page put before the lines (scrolled to the top): the place where the user left off moves down by
        // as many, and the view stays on the line it showed
        const grown = same && shownFirst && msgs.length && msgs[0] !== shownFirst ? msgs.indexOf(shownFirst) : -1
        const anchor = grown > 0 && list.contentHeight > list.height ? topRow() : null
        // Where the user left off was further back than the lines opened with (past history.py's CAP): found in a page
        if (grown > 0) readAt = readAt > 0 ? readAt + grown : leftAt ? msgs.filter(m => m.time <= leftAt).length : 0
        // The history came after the conversation opened (from soju, a moment later): where the user left off is
        // known only now. And one's own lines right after that place are read: no New line before what one just sent
        if (same && shownCount === 0 && msgs.length) { readAt = chat.read(id); leftAt = markerOf(id) }
        // nor before a service's note (#5193): it isn't anything to read
        while (readAt < msgs.length && (msgs[readAt].from === chat.me || msgs[readAt].kind === "note")) readAt++
        shownId = id
        shownCount = msgs.length
        shownFirst = msgs.length ? msgs[0] : null
        placing = true
        // A channel's lines naming the user are tinted (MessageLine, #5228)
        const net = ch ? ch.network : ""
        const rows = Lines.build(msgs, readAt, chat.me, 0, ch ? text => chat.named(text, net) : null)
        // Another conversation's rows are others, though a day's or the New line's key is the same there
        for (const r of rows) r.key = id + "|" + r.key
        lines = rows
        if (!same || first || seeking) Qt.callLater(arrive)
        else if (anchor) Qt.callLater(() => keep(anchor))
        // Scrolled back, nothing to do: the rows shown keep their places as rows come under them
        else Qt.callLater(() => { if (end) { list.positionViewAtEnd(); pinned = true } placing = false; nearTop() })
        Qt.callLater(countBelow)
    }
    // Where the user left off, as it was on opening: seen at once, the New line stays until another is opened
    property int readAt: 0
    property string leftAt: ""          // the read marker's time then
    // A line naming the user (MessageLine's tint; Lines.js says which)
    function namedAt(i) { return i >= 0 && i < lines.length && !!lines[i].named }
    readonly property bool atEndNow: (list.contentY, list.contentHeight, list.height, atEnd())
    function markerOf(id) { return chat.marker ? chat.marker(id) : "" }
    // The place of the one left is kept; not where none follows (the window going: its list may be emptied already)
    onIdChanged: { if (id) { keepPlace(shownId); places.flush() } hitKey = ""; seeking = null; seekPages = 0; readAt = chat.read(id); leftAt = markerOf(id); settled = false; rebuild(); info.open = false }
    function arrive() {
        const i = lines.findIndex(l => l.type === "new")
        const msgs = chat.messages(id)
        if (msgs.length && toPlace(msgs)) return
        // Read up to a line older than all of these: every one is new, so from the first, and the pages before come
        // on scrolling up (the New line among them)
        const further = i < 0 && leftAt !== "" && msgs.length > 0 && msgs[0].time > leftAt
        if (i > 0) list.positionViewAtIndex(i, ListView.Center)
        else if (further) list.positionViewAtBeginning()
        else list.positionViewAtEnd()
        pinned = atEnd()                // the one left may have been, and a view placed where it was emits nothing
        if (visible) chat.seen(id)
        settled = msgs.length > 0
        placing = false
        nearTop()
    }
    // Where the user was reading in this conversation on this computer (ReadingPlace, #5228): its top line, found again
    // among the lines; one older than them all is in a page before, asked for (#5234's older history) until it comes.
    // Used while the read marker hasn't moved on since (read to a later line on another device: from there instead).
    // Returns whether the view is placed or a page is on its way
    property var seeking: null          // the place looked for in the older pages
    property int seekPages: 0
    readonly property int seekMost: 12  // pages of 100 asked for one place at most
    function toPlace(msgs) {
        const p = places.get(id)
        // The marker as it was on opening (leftAt): seen() moves it to the latest line here while a page is sought
        if (!p || leftAt > (p.marker || "")) { seeking = null; return false }
        const n = lines.findIndex(r => r.type === "msg" && r.time === p.time && r.from === p.from && (r.text || "").slice(0, 40) === p.text)
        if (n < 0) {
            const older = msgs[0].time > p.time && chat.hasOlder && chat.hasOlder(id) && seekPages < seekMost
            if (!older) { seeking = null; return false }
            if (!chat.loadingOlder(id)) { seekPages++; chat.loadOlder(id) }
            seeking = p
            placing = false
            list.positionViewAtBeginning()
            return true
        }
        seeking = null
        list.positionViewAtIndex(n, ListView.Beginning)
        const item = list.itemAtIndex(n)
        if (item) list.contentY = Math.min(item.y + p.off, list.originY + list.contentHeight - list.height)
        pinned = atEnd()
        if (visible) chat.seen(id)
        settled = true
        placing = false
        countBelow()
        nearTop()
        return true
    }
    // This conversation's place now: its top message and how far past the top, or null at the end
    function keepPlace(cid) {
        if (chat.demo || !cid || cid !== shownId || !settled || placing || seeking || !lines.length || list.count !== lines.length) return
        // Following the end (pinned) is the end, though a row laid out late left the view short of it (#5240)
        if (pinned || atEnd()) { places.put(cid, null); return }
        let i = Math.max(0, list.indexAt(list.width / 2, list.contentY + 1))
        while (i < lines.length && lines[i].type !== "msg") i++
        const item = i < lines.length ? list.itemAtIndex(i) : null
        if (!item) return
        const r = lines[i]
        places.put(cid, { time: r.time, from: r.from, text: (r.text || "").slice(0, 40), off: list.contentY - item.y, marker: markerOf(cid) })
    }
    // The window closing: this one's place on the disk now (shell.qml's quit)
    function keepNow() { keepPlace(id); places.write() }
    ReadingPlace { id: places }
    Timer { id: placeSoon; interval: 400; onTriggered: root.keepPlace(root.id) }
    property bool pinned: true          // at the end when last scrolled: kept there as the view's height changes
    // Still following once the call comes (a scroll meanwhile let go of it)
    function followEnd() { if (pinned && !atEnd()) { list.positionViewAtEnd(); countBelow() } }
    // A pixel's slack: a fractional scale leaves contentY a hair above the bottom
    function atEnd() {
        return list.atYEnd || list.contentHeight <= list.height
            || list.contentY >= list.originY + list.contentHeight + list.bottomMargin - list.height - 1
    }

    // The messages under the view's foot, on the ↓ ball (#5228)
    property int below: 0
    function countBelow() {
        if (atEnd()) { below = 0; return }
        const i = list.indexAt(list.width / 2, list.contentY + list.height - 2)
        if (i < 0) { below = 0; return }
        let n = 0
        // A burst is one row of many lines (Lines.js): each counts
        for (let j = i + 1; j < lines.length; j++) if (lines[j].type === "msg") n += lines[j].text.split("\n").filter(t => t.trim()).length || 1
        below = n
    }
    // The ball and End (⌘End): to the latest line, gliding the last two screens of the way as the Claude threads do
    function toLatest() {
        glide.stop()
        const from = list.contentY
        list.positionViewAtEnd()
        const to = list.contentY
        if (Math.abs(to - from) < 2) return
        list.contentY = Math.max(from, to - list.height * 2)
        glide.to = to
        glide.start()
    }
    NumberAnimation {
        id: glide
        target: list; property: "contentY"; duration: 260; easing.type: Easing.OutCubic
        onFinished: { list.positionViewAtEnd(); root.pinned = true; root.countBelow() }
    }

    // A message found (#5534): its row in the middle of the view, highlighted until Esc takes the view back to the end
    // (leaveHit) or another conversation opens. Called once its lines are here (IrcChat.reached)
    property string hitKey: ""
    function reveal(hit) { Qt.callLater(() => placeHit(hit)) }
    function placeHit(hit) {
        const n = Found.rowOf(lines, hit)
        if (n < 0) return
        glide.stop()
        seeking = null; settled = true; placing = false
        list.positionViewAtIndex(n, ListView.Center)
        pinned = atEnd()
        hitKey = lines[n].key
        countBelow()
    }
    function leaveHit() {
        if (!hitKey) return false
        hitKey = ""
        toLatest()
        return true
    }

    // The first message at the top of the view, by its key, and how far it is past the top. The list keeps it there as a
    // page comes before it; this puts it back if a burst joined the page's last line (its key then the page's)
    function topRow() {
        let i = Math.max(0, list.indexAt(list.width / 2, list.contentY + 1))
        while (i < lines.length && lines[i].type !== "msg") i++
        const item = i < lines.length ? list.itemAtIndex(i) : null
        return item ? { key: lines[i].key, back: lines.length - i, off: list.contentY - item.y } : null
    }
    function keep(anchor) {
        let n = lines.findIndex(r => r.key === anchor.key)
        if (n < 0) n = lines.length - anchor.back
        n = Math.max(0, Math.min(lines.length - 1, n))
        list.positionViewAtIndex(n, ListView.Beginning)
        const item = list.itemAtIndex(n)
        if (item) list.contentY = item.y + anchor.off
        placing = false
        nearTop()
    }
    // Half a screen from the top: the page before, while soju has more (IrcChat.loadOlder asks once at a time)
    function nearTop() {
        if (settled && !placing && list.contentY - (list.originY - list.topMargin) < list.height * 0.5 && chat.hasOlder && chat.hasOlder(id))
            chat.loadOlder(id)
    }
    // One pane: j k pick rows without showing them, so they are seen once the conversation comes
    onVisibleChanged: if (visible && id) chat.seen(id)
    // A line in the conversation open is seen while it shows
    Connections {
        target: root.chat
        function onRevisionChanged() {
            root.rebuild()
            if (root.visible) root.chat.seen(root.id)
            // A page that didn't come (an error) while looking for the place: asked again, a few times at most
            if (root.seeking && !root.chat.loadingOlder(root.id)) Qt.callLater(root.arrive)
            placeSoon.restart()
        }
    }
    // The column the lines keep (MessageLine's and BubbleLine's), for the dividers to match. A narrow pane has 26 at
    // each side, as before; a wider one grows its sides up to the header's: the left under the header's name, the marks
    // level with the title (#5211), the right where the header's buttons end, so the column fills the pane (Jari,
    // #5273: capped and centred, it left wide empty sides). Its text keeps a readable width of its own (lineMax,
    // bubbleMax), counted in characters of the messages' font, so it follows the text's size
    readonly property real columnMax: bubbles ? 760 : 720     // the width at which the sides start to grow
    function colLeft(w) { return Math.max(26, Math.min((w - columnMax) / 2, header.nameItem.x)) }
    function colRight(w) { return Math.max(26, Math.min((w - columnMax) / 2, header.indent)) }
    function colSpan(w) { return Math.max(0, w - colLeft(w) - colRight(w)) }
    // A character's width in running text: the font's averageCharacterWidth is a third wider than a sentence's letters
    FontMetrics { id: textMetrics; font.family: root.c.font; font.pixelSize: Theme.size.text }
    readonly property string sample: "the quick brown fox jumps over the lazy dog, The Quick Brown Fox Jumps Over 1234567890."
    readonly property real charWidth: textMetrics.advanceWidth(sample) / sample.length
    readonly property real lineMax: Math.round(charWidth * 96)     // a channel line's text, as wide as before
    readonly property real bubbleMax: Math.round(charWidth * 80)   // a bubble's text, a little wider than before
    // Up to the header too (an older page loading, #5234): it sits above the first line, before y 0
    function scroll(pages) {
        const top = list.originY - list.topMargin, bottom = list.originY + list.contentHeight - list.height
        list.contentY = Math.max(top, Math.min(bottom, list.contentY + pages * list.height * 0.85))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        AppPageHeader {
            id: header
            Layout.fillWidth: true
            c: root.c
            titleSize: root.c.compact ? Theme.size.display : Theme.size.titleCompact     // a step under a page's (Jari, #5177)
            glyph: root.person ? "user" : "hash"
            title: root.person ? root.person.nick : root.ch ? root.ch.name.replace(/^#/, "") : ""
            subtitle: root.person ? (root.person.here ? "Here now" : "Not here now")
                    : root.ch ? (root.ch.topic || "") : ""
            // The topic on one line before the buttons; the whole of it, and where the channel is, a click on the name
            // away (Jari, #5182)
            subtitleShort: true
            clickableTitle: root.ch !== null
            onTitleClicked: info.open = !info.open
            // No robot's corner kept: Chat has no Claude (#5146), so the buttons sit at the right edge (Jari, #5182)
            AppIconButton {
                visible: root.onePane
                c: root.c; glyph: "arrow-left"; tip: "Channels"; keys: "Esc"
                onClicked: root.back()
            }
            // Pills of a page's size, as Tasks' and Home's (Jari, #5178: the bare glyphs were small targets)
            AppButton {
                id: moreButton
                c: root.c; large: true; width: 44
                anchors.verticalCenter: parent.verticalCenter
                glyph: "ellipsis"; glyphSize: 16
                onClicked: root.more(moreButton)
            }
            AppButton {
                visible: root.ch !== null
                c: root.c; large: true; width: 44
                anchors.verticalCenter: parent.verticalCenter
                glyph: "users"; glyphSize: 16; on: root.peopleShown
                tip: root.peopleShown ? "Hide users" : "Users"; keys: "w"
                onClicked: root.peopleToggled()
            }
        }
        // The header's room, with no line under it (#5191): a line there, level with nothing in the sidebar, made its
        // first heading (Channels) look too low
        Item { implicitHeight: 15 }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                id: list
                TouchScroll { view: list }
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                onContentYChanged: { root.nearTop(); root.countBelow(); placeSoon.restart(); if (!glide.running) root.pinned = root.atEnd() }
                // A card over the field (NameCard, the person away) shortens the view: one at the end stays there
                onHeightChanged: { if (root.pinned && root.settled) Qt.callLater(list.positionViewAtEnd); root.countBelow() }
                // A row whose height comes only after it is placed (a burst's wrapped lines, #5240) grows the content
                // under a view put at its end: it follows, else the last line is left under the field with the ↓
                onContentHeightChanged: if (root.pinned && root.settled && !root.placing && !glide.running) Qt.callLater(root.followEnd)
                // A short conversation sits at the foot, by the field, as in every messages app
                topMargin: Math.max(0, height - contentHeight)
                model: ScriptModel { values: root.lines; objectProp: "key" }
                // An older page coming (#5234), quietly at the top; then, in a conversation with one person, the calm
                // word about privacy, where it scrolls away. While older pages remain, the top line keeps its room
                // whether one is loading or not, so the lines don't move when a page comes; at the history's start it
                // takes none, the first line at the top (no "history begins" line, Jari #5265)
                header: Item {
                    width: list.width
                    height: begins.height + (root.person ? privacy.height + 20 : 0)
                    Text {
                        id: begins
                        readonly property bool older: (root.chat.revision, !!root.chat.hasOlder && root.shownCount > 0
                                                       && (root.chat.loadingOlder(root.id) || root.chat.hasOlder(root.id)))
                        width: list.width; height: older ? 30 : 0
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        textFormat: Text.PlainText
                        text: (root.chat.revision, older && root.chat.loadingOlder(root.id) ? "Loading earlier messages…" : "")
                        font.family: root.c.font; font.pixelSize: Theme.size.caption
                        color: root.c.faint
                    }
                    Row {
                        id: privacy
                        visible: root.person !== null
                        // Centred over the column the lines keep
                        x: root.colLeft(list.width) + (root.colSpan(list.width) - width) / 2
                        y: begins.height + 6
                        spacing: 8
                        width: Math.min(implicitWidth, list.width - 48)
                        Text {
                            text: Icons.g("lock-open"); font.family: Icons.familyLight; font.pixelSize: 14
                            color: root.c.faint; anchors.verticalCenter: words.verticalCenter
                        }
                        Text {
                            id: words
                            width: Math.min(implicitWidth, list.width - 72)
                            wrapMode: Text.Wrap
                            textFormat: Text.PlainText
                            text: "Only the two of you see this, but it isn't end-to-end encrypted: the network's admins could read it."
                            font.family: root.c.font; font.pixelSize: Theme.size.small
                            color: root.c.faint
                        }
                    }
                }
                footer: Item { width: list.width; height: 12 }
                delegate: Loader {
                    id: slot
                    required property var modelData
                    required property int index
                    width: list.width
                    // The message found, a stronger tint than a line naming the user's, behind it
                    Rectangle {
                        visible: slot.modelData.key === root.hitKey
                        z: -1
                        x: root.colLeft(slot.width) - 12; width: root.colSpan(slot.width) + 24
                        y: 2; height: slot.height - 4
                        radius: 12
                        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.20)
                        border.width: 1; border.color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.55)
                    }
                    sourceComponent: modelData.type === "day" ? dayLine : modelData.type === "new" ? newLine
                                   : modelData.type === "events" ? eventsLine : root.bubbles ? bubble : message
                    Component {
                        id: message
                        MessageLine {
                            c: root.c; line: slot.modelData; linkMenu: root.linkMenu
                            side: root.colLeft(width); end: side + root.colSpan(width); textMax: root.lineMax
                            named: root.namedAt(slot.index)
                            // A run's lines naming the user one after another share one tint
                            joinUp: named && !slot.modelData.head && root.namedAt(slot.index - 1)
                            joinDown: named && !slot.modelData.last && root.namedAt(slot.index + 1)
                            onNickClicked: (anchor, nick) => root.nickClicked(anchor, nick)
                        }
                    }
                    Component { id: bubble; BubbleLine { c: root.c; line: slot.modelData; linkMenu: root.linkMenu; side: root.colLeft(width); end: side + root.colSpan(width); textMax: root.bubbleMax } }
                }
            }

            // The round ↓ of the Claude threads (kit's ClaudeToEnd), over the column's foot while not at the end, with the
            // messages below the view on it (#5228)
            ClaudeToEnd {
                c: root.c
                follow: QtObject {
                    readonly property bool on: root.atEndNow
                    readonly property var view: list
                }
                count: root.below
                x: root.colLeft(parent.width) + root.colSpan(parent.width) / 2 - width / 2
                anchors.bottom: parent.bottom; anchors.bottomMargin: 14
                onClicked: root.toLatest()
            }
        }

        // One's name on this network (#5158): its reservation offered, or a name taken there, over the field
        NameCard {
            id: nameCard
            Layout.fillWidth: true
            Layout.maximumWidth: 760
            // Under the lines' column, its left edge with theirs in a wide pane
            Layout.alignment: Qt.AlignLeft
            Layout.leftMargin: Math.max(20, root.colLeft(root.width) - 6); Layout.rightMargin: 20; Layout.bottomMargin: 2
            c: root.c
            chat: root.chat
            network: root.ch ? root.ch.network : root.person ? root.person.network : ""
            onEscaped: root.back()
        }
        // They aren't here: said plainly, over the field, which then has nothing to send
        Rectangle {
            visible: root.person !== null && !root.person.here
            Layout.fillWidth: true
            Layout.leftMargin: 20; Layout.rightMargin: 20
            implicitHeight: away.implicitHeight + 18
            radius: 10
            color: Qt.rgba(root.c.warning.r, root.c.warning.g, root.c.warning.b, 0.12)
            Text {
                id: away
                x: 14; width: parent.width - 28
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: root.person ? root.person.nick + " isn't here now, so a message wouldn't reach them. You can write once they're back: their name turns green." : ""
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: root.c.text
            }
        }
        Composer {
            id: composer
            Layout.fillWidth: true
            c: root.c
            enabled: root.person ? root.person.here : root.ch !== null
            placeholder: root.person ? (root.person.here ? "Message " + root.person.nick : root.person.nick + " isn't here")
                       : root.ch ? "Message #" + root.ch.name.replace(/^#/, "") : ""
            // @ offers the channel's people, whoever spoke last first; with one person, them (#5226)
            mentionSource: () => root.person ? { people: [{ nick: root.person.nick, here: root.person.here }], spoke: {}, me: root.chat.me }
                         : root.ch ? { people: root.chat.people(root.id), spoke: People.lastSpoken(root.chat.messages(root.id)), me: root.chat.me }
                         : null
            onSent: text => { if (Running.isHelp(text)) root.help(); else root.chat.send(root.id, text) }
        }
    }

    // A channel's details, under its name: the whole topic, the network, how many are there (Jari, #5182)
    ChannelInfo {
        id: info
        c: root.c
        chat: root.chat
        channel: root.ch
        meOp: (root.chat.revision, !!root.ch && root.chat.meOp(root.ch.id))
        onInvite: root.invite()
        onFinished: composer.focusField()
        anchors.fill: parent
        cardX: header.nameItem.x - 18
        cardY: header.y + header.height + 6
        cardWidth: Math.min(520, root.width - cardX - 24)
    }

    Component {
        id: dayLine
        Item {
            implicitHeight: 40
            readonly property var line: parent ? parent.modelData : null
            Rectangle { id: dayRule; anchors.verticalCenter: parent.verticalCenter; x: root.colLeft(parent.width); width: root.colSpan(parent.width); height: 1; color: root.c.divider }
            Rectangle {
                anchors.centerIn: dayRule
                width: dayText.implicitWidth + 20; height: 20; radius: 10
                color: root.c.solid
                Text {
                    id: dayText
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: {
                        if (!parent.parent.line) return ""
                        const d = new Date(parent.parent.line.time), now = new Date()
                        const y = new Date(now.getTime() - 86400000)
                        if (Lines.sameDay(d, now)) return "Today"
                        if (Lines.sameDay(d, y)) return "Yesterday"
                        return Regional.format(d, "day")
                    }
                    font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.medium
                    color: root.c.dim
                }
            }
        }
    }
    Component {
        id: newLine
        Item {
            implicitHeight: 28
            Rectangle { anchors.verticalCenter: parent.verticalCenter; id: newRule; x: root.colLeft(parent.width); width: root.colSpan(parent.width); height: 1; color: root.c.primary; opacity: 0.6 }
            // Centred on the rule itself, as the day's chip is, so it stays in its middle at every width (#5305)
            Rectangle {
                anchors.centerIn: newRule
                width: newText.implicitWidth + 14; height: 18; radius: 9
                color: root.c.solid
                Text {
                    id: newText
                    anchors.centerIn: parent
                    text: "New"
                    font.family: root.c.font; font.pixelSize: Theme.size.caption; font.weight: Theme.weight.demibold
                    color: root.c.primary
                }
            }
        }
    }
    Component {
        id: eventsLine
        Item {
            id: ev
            readonly property var line: parent ? parent.modelData : null
            // Chat's own line (a new channel, what is wrong with a line typed, #5202): an icon in the marks' column, the
            // text as big as a message's and brighter than joins and leaves, to be read
            readonly property bool own: !!line && !!line.own
            implicitHeight: Math.max(own ? 30 : 24, quiet.implicitHeight + (own ? 12 : 8))
            Text {
                visible: ev.own
                // Centred in the posts' marks' column (MessageLine's 36), or before the text where bubbles have none
                x: root.colLeft(parent.width) + (root.bubbles ? 0 : 18 - width / 2)
                y: quiet.y + (quiet.lineCount > 1 ? 1 : (quiet.height - height) / 2)
                textFormat: Text.PlainText
                text: Icons.g(ev.line && ev.line.own ? ev.line.own : "info"); font.family: Icons.family; font.pixelSize: 16
                color: ev.line && ev.line.own === "circle-alert" ? root.c.warning : root.c.dim
            }
            Text {
                id: quiet
                // In line with the posts' text, past their marks (MessageLine's textX); bubbles have none (Chat's own
                // line: past its icon). Wrapped at the messages' readable width: a new channel's line (#5197) says how to
                // keep it, and must be read whole
                x: root.colLeft(parent.width) + (root.bubbles ? (ev.own ? 26 : 0) : 50)
                width: Math.min(root.colLeft(parent.width) + root.colSpan(parent.width) - x, root.bubbles ? root.bubbleMax : root.lineMax)
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.Wrap
                maximumLineCount: ev.own ? 5 : 3
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: ev.line ? ev.line.text : ""
                font.family: root.c.font; font.pixelSize: ev.own ? Theme.size.text : Theme.size.small
                lineHeight: ev.own ? 1.15 : 1
                color: ev.own ? root.c.dim : root.c.faint
            }
        }
    }
}

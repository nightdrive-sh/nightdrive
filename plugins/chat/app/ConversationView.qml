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
    property bool userAway: false       // no one at the window (shell.qml): lines coming don't take away the place they read to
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
    property var shownLast: null        // and the last one said, for where the user was when they went away (#5716)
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
        const own = !!last && !sameLine(last, shownLast) && (last.from === chat.me || !!last.answer)
        const end = follow.on || follow.atEnd() || own
        // An older page put before the lines (scrolled to the top): the place where the user left off moves down by
        // as many, and the view stays on the line it showed
        const grown = same && shownFirst && msgs.length && msgs[0] !== shownFirst ? msgs.indexOf(shownFirst) : -1
        // A reconnect's history starting elsewhere: the lines are counted anew
        const replaced = same && shownFirst !== null && msgs.length > 0 && msgs[0] !== shownFirst && grown < 0
        if (replaced && leftAt && lines.some(l => l.type === "new")) readAt = msgs.filter(m => m.time <= leftAt).length
        const anchor = (grown > 0 || replaced) && list.contentHeight > list.height ? topRow() : null
        // Where the user left off was further back than the lines opened with (past history.py's CAP): found in a page
        if (grown > 0) readAt = readAt > 0 ? readAt + grown : leftAt ? msgs.filter(m => m.time <= leftAt).length : 0
        // The history came after the conversation opened (from soju, a moment later): where the user left off is
        // known only now. And one's own lines right after that place are read: no New line before what one just sent
        if (same && shownCount === 0 && msgs.length) { readAt = chat.read(id); leftAt = markerOf(id) }
        // At the end when they went away, all of it read: the New line moves to what comes now, and the view follows only
        // until that line is in its middle, as on opening (FollowEnd.keepUp), so the place isn't scrolled away (#5716)
        if (!userAway || own) follow.marked = false
        else if (same && !first && end && !follow.marked && shownLast) {
            const seen = lastIndex(msgs, m => sameLine(m, shownLast))
            readAt = seen >= 0 ? seen + 1 : msgs.filter(m => m.time <= shownLast.time).length
            leftAt = shownLast.time
            follow.marked = true
        }
        // nor before a service's note (#5193), or a join while away: it isn't anything to read
        while (readAt < msgs.length && (msgs[readAt].from === chat.me || msgs[readAt].kind === "note"
                                        || follow.marked && !said(msgs[readAt]))) readAt++
        shownId = id
        shownCount = msgs.length
        shownFirst = msgs.length ? msgs[0] : null
        shownLast = msgs[lastIndex(msgs, said)] || null
        placing = true
        // A channel's lines naming the user are tinted (MessageLine, #5228)
        const net = ch ? ch.network : ""
        const rows = Lines.build(msgs, readAt, chat.me, 0, ch ? text => chat.named(text, net) : null)
        // Another conversation's rows are others, though a day's or the New line's key is the same there
        for (const r of rows) r.key = id + "|" + r.key
        follow.stop = rows.findIndex(l => l.type === "new")
        lines = rows
        if (!same || first || seeking) Qt.callLater(arrive)
        else if (anchor && !follow.on) Qt.callLater(() => keep(anchor))
        // Scrolled back, nothing to do: the rows shown keep their places as rows come under them
        else Qt.callLater(() => { if (end) follow.keepUp(); placing = false; nearTop() })
        Qt.callLater(countBelow)
    }
    function said(m) { return m.kind === "msg" || m.kind === "action" }
    // (QML's engine has no findLastIndex)
    function lastIndex(list, is) { let i = list.length - 1; while (i >= 0 && !is(list[i])) i--; return i }
    // The same line, read again by a reconnect too
    function sameLine(a, b) { return !!b && (a === b || !!a.id && a.id === b.id) }
    // Gone away: what comes from now on is new to them
    onUserAwayChanged: if (userAway) follow.marked = false
    // Where the user left off, as it was on opening: seen at once, the New line stays until another is opened, or until
    // lines come while they are away
    property int readAt: 0
    property string leftAt: ""          // the read marker's time then
    // A line naming the user (MessageLine's tint; Lines.js says which)
    function namedAt(i) { return i >= 0 && i < lines.length && !!lines[i].named }
    function markerOf(id) { return chat.marker ? chat.marker(id) : "" }
    // The place of the one left is kept; not where none follows (the window going: its list may be emptied already)
    onIdChanged: { if (id !== quietId) quietId = ""; if (id) { keepPlace(shownId); places.flush() } follow.glide.stop(); follow.marked = false; hitKey = ""; seeking = null; seekPages = 0; readAt = chat.read(id); leftAt = markerOf(id); settled = false; rebuild(); info.open = false }
    function arrive() {
        const i = lines.findIndex(l => l.type === "new")
        const msgs = chat.messages(id)
        if (msgs.length && toPlace(msgs)) return
        // Read up to a line older than all of these: every one is new, so from the first, and the pages before come
        // on scrolling up (the New line among them)
        const further = i < 0 && leftAt !== "" && msgs.length > 0 && msgs[0].time > leftAt
        if (i > 0) follow.centre(i)
        else if (further) { list.positionViewAtBeginning(); follow.on = follow.atEnd() }
        else follow.toEnd()
        if (visible) seen()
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
        follow.settleAt(item ? item.y + p.off : list.contentY)
        if (visible) seen()
        settled = true
        placing = false
        countBelow()
        nearTop()
        return true
    }
    // This conversation's place now: its top message and how far past the top, or null at the end
    function keepPlace(cid) {
        if (chat.demo || !cid || cid !== shownId || !settled || placing || seeking || !lines.length || list.count !== lines.length) return
        // Following the end is the end, though a row laid out late left the view short of it (#5240)
        if (follow.on || follow.atEnd()) { places.put(cid, null); return }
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
    // At the end until the user scrolls away from it: rows laid out late don't leave the view short of it (#5674)
    FollowEnd {
        id: follow
        view: list; touch: touch
        ready: root.settled && !root.placing
        onMoved: root.countBelow()
    }

    // The messages under the view's foot, on the ↓ ball (#5228)
    property int below: 0
    function countBelow() {
        if (follow.atEnd()) { below = 0; return }
        const i = list.indexAt(list.width / 2, list.contentY + list.height - 2)
        if (i < 0) { below = 0; return }
        let n = 0
        // A burst is one row of many lines (Lines.js): each counts
        for (let j = i + 1; j < lines.length; j++) if (lines[j].type === "msg") n += lines[j].text.split("\n").filter(t => t.trim()).length || 1
        below = n
    }
    // The ball and End (⌘End)
    function toLatest() { follow.glideToEnd() }

    // A message found (#5534): its row in the middle of the view, highlighted until Esc takes the view back to the end
    // (leaveHit) or another conversation opens. Called once its lines are here (IrcChat.reached)
    property string hitKey: ""
    function reveal(hit) { Qt.callLater(() => placeHit(hit)) }
    function placeHit(hit) {
        const n = Found.rowOf(lines, hit)
        if (n < 0) return
        seeking = null; settled = true; placing = false
        follow.centre(n)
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
    onVisibleChanged: if (visible && id) seen()
    // Back after a restart or a crash (ChatKeep), with no one to say they are there: what came meanwhile stays unread
    // until the user does something, a key, the pointer, a scroll
    property string quietId: ""
    function seen() { if (id !== quietId) chat.seen(id) }
    function acted() { if (!quietId) return; quietId = ""; if (visible && id) seen() }
    Connections {
        target: root.c
        enabled: root.quietId !== ""
        ignoreUnknownSignals: true
        function onKeyboardChanged() { root.acted() }
        function onPointerAwayChanged() { root.acted() }
    }
    Connections { target: composer; enabled: root.quietId !== ""; function onTextChanged() { if (!composer.putting) root.acted() } }
    Connections { target: touch; enabled: root.quietId !== ""; function onScrolled() { root.acted() } }
    HoverHandler {
        enabled: root.quietId !== ""
        property var from: null         // the window opening under a pointer standing still is no move
        onPointChanged: {
            const p = point.scenePosition
            if (!from) from = p
            else if (Math.abs(p.x - from.x) + Math.abs(p.y - from.y) > 4) root.acted()
        }
    }
    // A line in the conversation open is seen while it shows
    Connections {
        target: root.chat
        function onRevisionChanged() {
            root.rebuild()
            if (root.visible) root.seen()
            // A page that didn't come (an error) while looking for the place: asked again, a few times at most
            if (root.seeking && !root.chat.loadingOlder(root.id)) Qt.callLater(root.arrive)
            placeSoon.restart()
        }
    }
    // The column the lines, the dividers, the cards and the message field share, at every width: from the header's # (or
    // the person's mark) to its buttons' end (Jari, #5714: nothing indented under the name). The left counts the glyph's
    // own empty side (4 of Lucide's 24), so the edges meet what is seen of the #. The text keeps a readable width of its
    // own (lineMax, bubbleMax), counted in characters of the messages' font, so it follows the text's size
    readonly property real colLeft: header.indent + Math.round(header.titleSize * 0.95 * 4 / 24)
    readonly property real colRight: header.indent
    function colSpan(w) { return Math.max(0, w - colLeft - colRight) }
    // A character's width in running text: the font's averageCharacterWidth is a third wider than a sentence's letters
    FontMetrics { id: textMetrics; font.family: root.c.font; font.pixelSize: Theme.size.text }
    readonly property string sample: "the quick brown fox jumps over the lazy dog, The Quick Brown Fox Jumps Over 1234567890."
    readonly property real charWidth: textMetrics.advanceWidth(sample) / sample.length
    readonly property real lineMax: Math.round(charWidth * 96)     // a channel line's text, as wide as before
    readonly property real bubbleMax: Math.round(charWidth * 80)   // a bubble's text, a little wider than before
    // Up to the header too (an older page loading, #5234): it sits above the first line, before y 0
    function scroll(pages) {
        const top = list.originY - list.topMargin, bottom = list.originY + list.contentHeight - list.height
        const y = list.contentY + pages * list.height * 0.85
        follow.marked = false
        // At most the page asked for: the bottom is a guess until the last row is made (FollowEnd.lastMade)
        if (y >= bottom && follow.lastMade()) { follow.toEnd(); return }
        list.contentY = Math.max(top, Math.min(bottom, y))
        follow.scrolled()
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
            back: root.onePane; backTip: "Channels"
            onBackClicked: root.back()
            // No robot's corner kept: Chat has no Claude (#5146), so the buttons sit at the right edge (Jari, #5182)
            // Pills of a page's size, as Tasks' and Home's (Jari, #5178: the bare glyphs were small targets)
            AppButton {
                id: moreButton
                c: root.c; large: true
                glyph: "ellipsis"
                onClicked: root.more(moreButton)
            }
            AppButton {
                visible: root.ch !== null
                c: root.c; large: true
                glyph: "users"; on: root.peopleShown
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
                TouchScroll { id: touch; view: list }
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                onContentYChanged: { root.nearTop(); root.countBelow(); placeSoon.restart() }
                onHeightChanged: root.countBelow()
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
                        x: root.colLeft + (root.colSpan(list.width) - width) / 2
                        y: begins.height + 6
                        spacing: 8
                        width: Math.min(implicitWidth, root.colSpan(list.width))
                        Text {
                            text: Icons.g("lock-open"); font.family: Icons.familyLight; font.pixelSize: 14
                            color: root.c.faint; anchors.verticalCenter: words.verticalCenter
                        }
                        Text {
                            id: words
                            width: Math.min(implicitWidth, root.colSpan(list.width) - 22)     // past the lock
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
                        x: root.colLeft - 12; width: root.colSpan(slot.width) + 24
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
                            side: root.colLeft; end: side + root.colSpan(width); textMax: root.lineMax
                            named: root.namedAt(slot.index)
                            // A run's lines naming the user one after another share one tint
                            joinUp: named && !slot.modelData.head && root.namedAt(slot.index - 1)
                            joinDown: named && !slot.modelData.last && root.namedAt(slot.index + 1)
                            onNickClicked: (anchor, nick) => root.nickClicked(anchor, nick)
                        }
                    }
                    Component { id: bubble; BubbleLine { c: root.c; line: slot.modelData; linkMenu: root.linkMenu; side: root.colLeft; end: side + root.colSpan(width); textMax: root.bubbleMax } }
                }
            }

            // The round ↓ of the Claude threads (kit's ClaudeToEnd), over the column's foot while not at the end, with the
            // messages below the view on it (#5228)
            ClaudeToEnd {
                c: root.c
                follow: QtObject {
                    readonly property bool on: follow.there
                    readonly property var view: list
                }
                count: root.below
                x: root.colLeft + root.colSpan(parent.width) / 2 - width / 2
                anchors.bottom: parent.bottom; anchors.bottomMargin: 14
                onClicked: root.toLatest()
            }
        }

        // One's name on this network (#5158): its reservation offered, or a name taken there, over the field
        NameCard {
            id: nameCard
            Layout.fillWidth: true
            Layout.maximumWidth: 760
            Layout.alignment: Qt.AlignLeft
            Layout.leftMargin: root.colLeft; Layout.rightMargin: root.colRight; Layout.bottomMargin: 2
            c: root.c
            chat: root.chat
            network: root.ch ? root.ch.network : root.person ? root.person.network : ""
            onEscaped: root.back()
        }
        // They aren't here: said plainly, over the field, which then has nothing to send
        Rectangle {
            visible: root.person !== null && !root.person.here
            Layout.fillWidth: true
            Layout.leftMargin: root.colLeft; Layout.rightMargin: root.colRight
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
            side: root.colLeft; sideEnd: root.colRight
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
        cardX: header.nameItem.x - 18 - (header.back ? 44 : 0)      // the back arrow's room given to the card: a narrow window
        cardY: header.y + header.height + 6
        cardWidth: Math.min(520, root.width - cardX - 24)
    }

    Component {
        id: dayLine
        Item {
            implicitHeight: 40
            readonly property var line: parent ? parent.modelData : null
            Rectangle { id: dayRule; anchors.verticalCenter: parent.verticalCenter; x: root.colLeft; width: root.colSpan(parent.width); height: 1; color: root.c.divider }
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
            Rectangle { anchors.verticalCenter: parent.verticalCenter; id: newRule; x: root.colLeft; width: root.colSpan(parent.width); height: 1; color: root.c.primary; opacity: 0.6 }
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
                x: root.colLeft + (root.bubbles ? 0 : 18 - width / 2)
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
                x: root.colLeft + (root.bubbles ? (ev.own ? 26 : 0) : 50)
                width: Math.min(root.colLeft + root.colSpan(parent.width) - x, root.bubbles ? root.bubbleMax : root.lineMax)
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

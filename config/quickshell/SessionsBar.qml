import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "SessionGroups.js" as Groups
import "SessionsFit.js" as Fit
import "SessionsTime.js" as Times

// The bottom bar (called the sessions bar before #4548): every Claude Code session (Claude.qml, the Claude menu's own
// list) in a row at the bottom of the main screen, edge to edge like the top bar, with its exclusive zone so tiled windows
// make room. On by default, and each of its parts apart (the sessions, their +, the quick tasks, Ask Claude):
// Settings › Bottom bar (BottomBar.qml). There while any part shows, sessions or none (#3792):
// without its + the sessions' part shows only while there are some.
// A chip (SessionChip.qml) per session; a click goes to its window. No card on hover: the window shows it all (#4006).
// A session that opened others (nightdrive ask from it: a project manager) leads a group of them, first and
// in bold (no lines between them: the bar reads quieter). Groups and lone sessions follow each other, a dot between
// each (SessionGroups.js); a chip is as wide as its name, and the chips share the bar equally only when they don't
// fit, the last ones behind a +N when not even their icons do (SessionsFit.js, SessionsMore.qml; #5836).
// Its background is the top bar's (TopBar.windowBg), so it follows Settings › Top bar opacity.
// Each chip but a lead's ends with how long it has worked or waited (Claude.sessions' since), once past TIME_AFTER
// (SessionsTime.js); crowded, the times go first, then the names (the leads keep theirs). A done session (the green check) shows no time:
// how long ago it finished took the room from its name (#2443). A session named "#N topic" (the PM's) shows the
// number small before its time instead of in its name, which starts with a capital (#2427), and the time in brackets
// ("#2427 8 min" read as one number); the number goes before the name is shortened (SessionChip.tagShown). The number
// is hidden for now (showTaskTag; #3043). A run inside a task shows "in #N" there instead while that task's own
// finished run is left out of the bar (runs_bar.py, #4499).
// At its right end Ask Claude's button (SessionsAsk.qml, #3704), which opens its conversation floating above it, and
// left of it the quick tasks' icons (SessionsQuick.qml, #4491): notifications put off with Later and steps of your own,
// each opening its thing. Inbox's mailbox was here too; it is the top bar's alone now (#4486). After the last chip a +
// (SessionsNew.qml, #3792): today's tasks to start one, or a new session; it can be turned off alone (#6358).
PanelWindow {
    id: sb
    readonly property int barH: Theme.barHeight   // as tall as the top bar
    readonly property int chipH: Theme.pillHeight   // as the top bar's workspace highlight
    readonly property int pad: 8          // from the screen's edges
    readonly property int gap: 2          // between chips: a hair apart, so neighbouring boxes never touch
    readonly property int dotW: 8         // the dot between groups, with a gap on each side
    readonly property int dotPad: 10      // more room on the dot's left: a chip with no box ends close to it otherwise
    readonly property int dotPadR: 11     // and on its right, so it sits midway (the next icon has its padding too)
    readonly property int dotTight: 12    // a dot with its room on a crowded bar, where the chips are icons (#5836)
    readonly property int moreW: 38       // the +N chip: room for "+99"
    readonly property int maxLead: 180    // a lead's name, at most
    readonly property int maxChip: 240    // another chip's name and time, at most: shorter for the quick tasks (#4491)
    readonly property int timeGap: 10     // between a name and its time (or its tag)
    readonly property int tagGap: 5       // between a tag and its time
    readonly property int minChip: 34     // the icon alone
    readonly property int textMin: 72     // narrower than this, a name shows too little ("#…"): the icon alone instead
    readonly property int chipPad: 10     // a chip's side padding
    readonly property int iconW: 16
    // When a time shows and when it turns orange: SessionsTime.js's TIME_AFTER and STUCK_AFTER (30 min, 1 h; #5500)
    readonly property int urgentAfter: 180 // a permission request unseen this long: its chip red and hopping faster (#3182)
    // The task number of a "#N topic" session on its chip: hidden for now (#3043), its room goes to the name; the
    // Claude menu keeps the full name. Kept as a switch, as it may come back or become a setting
    readonly property bool showTaskTag: false
    // The dot between groups: a quiet grey from the theme
    readonly property color line: Qt.rgba(Theme.dim.r, Theme.dim.g, Theme.dim.b, 0.38)

    // The main screen (MainScreen.qml: Arrange displays' Main display)
    readonly property var mainScreen: MainScreen.screen
    readonly property var sessions: Claude.sessions
    readonly property var items: Groups.row(sessions, Claude.keptLeads)
    // The Repeater's model is the items' keys, not the items: a new array on every claude-sessions poll would make it
    // build every chip anew, and the one under the mouse would lose its hover and its card (#2404). ScriptModel keeps
    // the delegate of a key that stays; each looks its item up by key. A chip's key is its window, a dot's the chip
    // after it.
    readonly property var keys: items.map((it, i) => it.kind === "dot" ? "dot " + items[i + 1].session.address
                                                                        : it.session.address)
    readonly property var byKey: {
        const m = {}
        items.forEach((it, i) => m[keys[i]] = it)
        return m
    }

    // The drawer (⌘D, Drawer.qml) open on the bar's screen hides the bar (#2426): a Top-layer surface is drawn over
    // every window, and its exclusive zone would keep the drawer's windows and the empty-drawer panel above it. Hidden,
    // its room goes back, so both reach the screen's bottom; the windows behind reflow under the dimmed drawer.
    property bool drawerOpen: false
    Connections {
        target: Hyprland
        function onRawEvent(e) {
            if (e.name !== "activespecial") return
            const [ws, mon] = e.data.split(",")
            if (sb.mainScreen && mon === sb.mainScreen.name) sb.drawerOpen = ws === "special:drawer"
        }
    }

    // Claude.barShown starts from these (and claude-notify asks it)
    Binding { target: Claude; property: "barVisible"; value: sb.visible }
    Binding { target: Claude; property: "barSessions"; value: BottomBar.sessions }
    Binding { target: Claude; property: "barScreen"; value: sb.mainScreen ? sb.mainScreen.name : "" }

    screen: mainScreen
    // The quick tasks alone are nothing to show while there are none, nor the sessions without their +: no empty strip
    visible: (BottomBar.newButton || (BottomBar.sessions && sessions.length > 0) || BottomBar.ask || quick.shows) && mainScreen !== null && !drawerOpen
    anchors { bottom: true; left: true; right: true }
    implicitHeight: barH
    color: TopBar.windowBg
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "nightdrive-sessions"

    function label(it) {
        const s = it.session
        const name = untagged(s.name || "")
        return it.lead && name ? Groups.shortName(name) : name || s.topic || s.project
    }
    // "#2427 topic": the task number, shown apart (the Claude menu keeps the full name). A session on another Claude
    // Code account shows only in that account's Claude menu: on the chip it took room for little (#3043)
    // A run inside a task whose own (idle) run runs_bar.py hides meanwhile names that task: "in #N", as small as a tag
    // and dropped first when crowded (#4499)
    function tag(it) {
        const p = it.session && it.session.parentTask
        if (p) return "in #" + p
        if (!showTaskTag) return ""
        const m = /^(#\d+)\s+\S/.exec(it.session && it.session.name || "")
        return m ? m[1] : ""
    }
    function tagKept(it) { return !!(it.session && it.session.parentTask) }
    function untagged(name) {
        const m = /^#\d+\s+(\S.*)$/.exec(name)
        return m ? m[1].charAt(0).toUpperCase() + m[1].slice(1) : name
    }

    FontMetrics { id: fm; font { family: Theme.font; pixelSize: Theme.size.body; weight: Theme.weight.demibold } }   // a lead's name
    FontMetrics { id: nfm; font { family: Theme.font; pixelSize: Theme.size.body; weight: Theme.weight.medium } }   // the others' names
    FontMetrics { id: tfm; font { family: Theme.font; pixelSize: Theme.size.caption; weight: Theme.weight.demibold } }
    FontMetrics { id: gfm; font { family: Theme.font; pixelSize: Theme.size.caption } }   // the tags
    // A tag's room after the name: the gap before it and the tag (the gap before the time is counted with the time)
    function tagW(it) {
        const g = tag(it)
        return g ? Math.ceil(timeGap + gfm.advanceWidth(g)) : 0
    }
    // A typical time's room, for when shared chips are too narrow to show theirs (an unshared chip fits its time as is)
    readonly property int timeW: Math.ceil(tfm.advanceWidth("59 min")) + 6

    // Now, in epoch seconds, while the bar shows. The times are in minutes, and each tick measures every chip again
    // (layout reads them through chipTime), so not each second (#5781)
    property real now: Date.now() / 1000
    Timer { interval: 10000; repeat: true; triggeredOnStart: true; running: sb.visible; onTriggered: sb.now = Date.now() / 1000 }
    function age(since) { return Times.age(since, now) }

    // A chip's time: none on a done one (#2443), whose name matters more than how long ago it finished
    function chipTime(s) { return s && !s.done ? age(s.since) : "" }

    // The row: groups and lone sessions one after another, with no shares of their own (#2410), the room
    // after the last chip left empty. A lead's chip is as wide as its (bold) name, with no time; every other chip as wide
    // as its name and time. How they give way when they don't all fit, and what this returns: SessionsFit.js.
    readonly property var layout: {
        const n = items.length
        if (n === 0) return { widths: [], times: [], icons: [], hidden: [], more: 0 }
        const leadW = it => Math.min(maxLead, Math.ceil(2 * chipPad + iconW + 6 + fm.advanceWidth(label(it)) + tagW(it)))
        // The time as it reads now: it grows a step at 1 h and 10 h (the font's digits are one width)
        // Past maxChip the chip drops its tag (SessionChip.tagShown), so it is sized without one: sized with it and then
        // capped, the tag's room stayed empty after the time (#2467)
        const ownW = it => {
            const t = chipTime(it.session)
            const g = tagW(it)
            const base = 2 * chipPad + iconW + 6 + nfm.advanceWidth(label(it))
            const tagged = Math.ceil(base + g + (t ? (g ? tagGap + tfm.advanceWidth("(" + t + ")")
                                                        : timeGap + tfm.advanceWidth(t)) : 0))
            if (!g || tagged <= maxChip) return Math.min(maxChip, tagged)
            // A parent's "in #N" is kept (SessionChip.tagKept): the name takes what maxChip leaves, the tag comes on top
            if (tagKept(it)) return Math.ceil(Math.min(maxChip, base) + tagged - base)
            return Math.min(maxChip, Math.ceil(base + (t ? timeGap + tfm.advanceWidth(t) : 0)))
        }
        const own = items.map(it => it.kind === "dot" ? 0 : it.lead ? leadW(it) : ownW(it))
        const room = width - 2 * pad - (BottomBar.newButton ? newBtn.width : 0) - (quick.shows ? quick.width + gap : 0) - (ask.shows ? ask.width + gap : 0)
        const keep = i => {
            const s = items[i].session
            return s.asking ? 2 : s.wants || s.address === Claude.shownAddr ? 1 : 0
        }
        return Fit.fit(items, own, room, keep, { gap: gap, dot: dotW + dotPad + dotPadR, dotTight: dotTight, minChip: minChip,
                                                 textMin: textMin, timeW: timeW, more: moreW })
    }
    readonly property var widths: layout.widths

    Row {
        id: row
        visible: BottomBar.sessions
        x: sb.pad
        anchors.verticalCenter: parent.verticalCenter
        spacing: sb.gap
        Repeater {
            model: ScriptModel { values: sb.keys }
            delegate: Item {
                id: cell
                required property var modelData     // its key
                required property int index
                readonly property var it: sb.byKey[modelData] || ({ kind: "dot" })
                visible: !sb.layout.hidden[index]   // behind the +N: a Row leaves no room for it
                width: sb.widths[index] || sb.minChip
                height: sb.chipH
                Rectangle {
                    visible: cell.it.kind === "dot"
                    anchors.centerIn: parent
                    anchors.horizontalCenterOffset: cell.width > sb.dotTight ? (sb.dotPad - sb.dotPadR) / 2 : 0
                    width: 4; height: 4; radius: 2
                    color: sb.line
                }
                SessionChip {
                    id: chip
                    visible: cell.it.kind === "chip"
                    anchors.fill: parent
                    session: cell.it.session || ({})
                    lead: !!cell.it.lead
                    text: visible ? sb.label(cell.it) : ""
                    iconOnly: !!sb.layout.icons[cell.index]
                    showTime: !!sb.layout.times[cell.index]
                    tag: visible ? sb.tag(cell.it) : ""   // the chip shows it only while its name fits beside it
                    tagKept: sb.tagKept(cell.it)   // but "in #N" before the name's end (#4499)
                    tagGap: sb.tagGap
                    time: visible ? sb.chipTime(chip.session) : ""
                    stuck: !chip.session.background && Times.stuck(chip.working, chip.asking, chip.session.since, sb.now)
                    urgent: chip.permission && chip.hop && chip.session.since > 0 && sb.now - chip.session.since >= sb.urgentAfter
                    padding: sb.chipPad
                    timeGap: sb.timeGap
                    active: !!cell.it.session && cell.it.session.address === Claude.shownAddr
                    onClicked: Claude.focus(cell.it.session)
                }
            }
        }
        SessionsMore {
            count: sb.layout.more
            width: sb.moreW
            height: sb.chipH
        }
        SessionsNew {
            id: newBtn
            visible: BottomBar.newButton   // a Row leaves no room for it otherwise
            bar: sb
            height: sb.chipH
        }
    }

    SessionsAsk {
        id: ask
        bar: sb
        shows: BottomBar.ask
        visible: shows
        anchors { right: parent.right; rightMargin: sb.pad; verticalCenter: parent.verticalCenter }
        height: sb.chipH
    }
    SessionsQuick {
        id: quick
        bar: sb
        anchors { right: parent.right; rightMargin: sb.pad + (ask.shows ? ask.width + sb.gap : 0); verticalCenter: parent.verticalCenter }
        height: sb.chipH
    }
}

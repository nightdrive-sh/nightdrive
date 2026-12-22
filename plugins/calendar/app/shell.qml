import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "Dates.js" as Dates
import "Proposals.js" as Proposals
import "kit/SharedKeys.js" as Shared

// Nightdrive Calendar: the calendars in the sidebar, the month, the week, the day or the agenda on the right, over the
// events the sync keeps in ~/.local/share/calendar (`calendar events` reads them by khal). An event opens in EventPanel;
// a new one is added, and one opened is changed, in EventEditor (`calendar add`, `calendar edit`), or deleted after
// EventDelete asks (`calendar delete`). / searches them (SearchView). ⌘, opens Settings (SettingsPanel: the reminders,
// which lib/remind.py notifies; a reminder's Open comes back here as showEvent; the Google accounts, added in
// GoogleAddPanel and signed in by GoogleSignIn). Claude beside it (⌘J) is CalendarClaude.qml's: what it proposes shows in
// the views faint (Proposals.js) until the user accepts it in its card.
ShellRoot {
    id: shell
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        // Dictation in the middle of a sentence reads the text before the cursor here (kit/AppDictation.qml, #3813)
        AppDictation { ipc: true }
        title: "Calendar"
        implicitWidth: 1200
        implicitHeight: 820
        color: c.bg
        // Closing the window (⌘W) quits Calendar, as Contacts
        onClosed: keep.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        readonly property QtObject look: c
        // The picked day and the one under the pointer are whole cells here, not rows: the kit's sel and hover would
        // fill a large part of the month, so the views take them fainter (Jari 2.11.)
        readonly property color dayPicked: Qt.rgba(c.sel.r, c.sel.g, c.sel.b, 0.55)
        readonly property color dayHover: Qt.rgba(c.sel.r, c.sel.g, c.sel.b, 0.25)

        // `calendar sync`, add and delete ask for a reload once they are done
        IpcHandler {
            target: "calendar"
            function refresh(): void { win.reload() }
            function today(): void { win.pickDay(Dates.iso(new Date())) }
            // A day, YYYY-MM-DD (`calendar show DAY`)
            function showDay(day: string): void { if (/^\d{4}-\d{2}-\d{2}$/.test(day)) win.pickDay(day) }
            // "month", "week", "day" or "agenda" (`calendar month`, `week`, `day`, `agenda`)
            function setView(view: string): void { if (["month", "week", "day", "agenda"].indexOf(view) >= 0) { win.searching = false; win.view = view } }
            // The search, with these words (`calendar search [TEXT]`)
            function search(text: string): void { win.openSearch(text) }
            // The new event panel on a day, YYYY-MM-DD, or the picked one (`calendar new [DAY]`)
            function newEvent(day: string): void { win.newEvent(/^\d{4}-\d{2}-\d{2}$/.test(day) ? day : win.day) }
            // Settings (the kit's `calendar settings`)
            function openSettings(): void { settingsPanel.open() }
            // An event open on its day (a reminder's Open: `calendar open-event CALENDAR UID [DAY]`), once the day's
            // events are read; DAY tells a recurring event's time apart
            function showEvent(calendar: string, uid: string, day: string): void { win.showEvent(calendar, uid, day) }
            // Claude beside the calendar, shown or hidden; ask: a line to it, as written in its field (#5132)
            function claude(shown: bool): void { win.showClaude(shown) }
            function ask(text: string): void { win.showClaude(true); claude.send(text) }
        }

        readonly property int headerHeight: 22  // the sidebar's title line and the view's header, as Contacts'
        readonly property string command: Quickshell.shellDir + "/../bin/calendar"

        property var calendars: []          // [{ id, name, color, source, read_only, events }]
        property bool loaded: false
        // The sidebar's rows: every calendar together, then each one
        readonly property var sources: [{ id: "", name: "All calendars", color: "", events: -1 }].concat(calendars)
        property int source: 0
        property string view: "month"       // or "week", "day", "agenda"
        property string day: Dates.iso(new Date())
        property var events: []             // the range's, every calendar's
        property string range: ""           // "FROM TO" of events, or of the read under way
        property string eventsRange: ""     // "FROM TO" of events as read: Claude's cards know a gone one by it
        // What the views draw: the events, with Claude's proposals that wait in place (Proposals.js, #5132)
        readonly property var shown: Proposals.apply(events, claude.proposed, calendars)
        // The events by day, of the picked calendar: { "YYYY-MM-DD": [event] }, a multi-day event on each of its days
        readonly property var byDay: {
            const out = {}
            const only = (sources[source] || {}).id || ""
            for (const e of shown) {
                if (only && e.calendar !== only) continue
                for (let d = Dates.parse(e.start); Dates.iso(d) <= Dates.lastDay(e); d = Dates.addDays(d, 1)) {
                    const k = Dates.iso(d)
                    ;(out[k] = out[k] || []).push(e)
                }
            }
            return out
        }

        // The week of the picked day, for the week view and its list
        readonly property var weekDays: {
            const first = Dates.weekFirst(Dates.parse(day), Regional.weekStart)
            return [0, 1, 2, 3, 4, 5, 6].map(i => Dates.iso(Dates.addDays(first, i)))
        }
        // The agenda: the days from the picked one on, a page of them at a time
        readonly property int agendaDays: 30
        // Its days that have events, each day's all-day and multi-day ones first, as DayList's
        readonly property var agendaGroups: {
            const out = []
            for (let i = 0, d = Dates.parse(day); i < agendaDays; i++, d = Dates.addDays(d, 1)) {
                const list = byDay[Dates.iso(d)]
                if (list && list.length)
                    out.push({ day: Dates.iso(d), events: list.slice().sort((a, b) => (Dates.spansDays(b) - Dates.spansDays(a)) || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0)) })
            }
            return out
        }
        // What the view shows: the month's six weeks, the week, the day, or the agenda's days
        function viewRange() {
            const d = Dates.parse(day)
            if (view === "day") return [day, Dates.iso(Dates.addDays(d, 1))]
            if (view === "agenda") return [day, Dates.iso(Dates.addDays(d, agendaDays))]
            const from = view === "month" ? Dates.monthDays(d.getFullYear(), d.getMonth(), Regional.weekStart)[0] : Dates.weekFirst(d, Regional.weekStart)
            return [Dates.iso(from), Dates.iso(Dates.addDays(from, view === "month" ? 42 : 7))]
        }
        function load(force) {
            const r = viewRange()
            if (!force && r.join(" ") === range) return
            range = r.join(" ")
            reader.command = [command, "events", "--json", "--limit", "100000", r[0], r[1]]
            reader.running = true
        }
        function reload() { calReader.running = true; load(true); if (settingsPanel.visible) settingsPanel.load() }
        onDayChanged: load(false)
        onViewChanged: load(false)

        Process {
            id: calReader
            command: [win.command, "calendars", "--json"]
            stdout: StdioCollector {
                onStreamFinished: {
                    try { win.calendars = JSON.parse(text).calendars } catch (e) { console.warn("calendar calendars: " + e); return }
                    win.loaded = true
                    win.source = Math.min(win.source, win.sources.length - 1)
                }
            }
        }
        Process {
            id: reader
            stdout: StdioCollector {
                id: readOut
                onStreamFinished: {
                    let d
                    try { d = JSON.parse(text) } catch (e) { return }
                    // Only the range asked last: a quick ‹ › ‹ mustn't leave an older month's events on screen
                    if (d.from + " " + d.to === win.range) { win.events = d.events; win.eventsRange = win.range; win.openPending() }
                }
            }
            stderr: StdioCollector { onStreamFinished: if (text.trim()) win.say(text.trim().split("\n").pop(), false, true) }
        }
        Component.onCompleted: { calReader.running = true; load(true); keys.forceActiveFocus() }

        function pickDay(d) { day = d; panes.pane = "view" }
        // A proposal's day from its card: in sight, also where the card covers the calendar
        function showProposalDay(d) { if (claudeCovers) showClaude(false); pickDay(d) }
        // The month, week, day or the agenda's days before (-1) or after (1)
        function page(n) {
            const d = Dates.parse(day)
            day = view === "month" ? Dates.iso(new Date(d.getFullYear(), d.getMonth() + n, 1))
                : Dates.iso(Dates.addDays(d, (view === "week" ? 7 : view === "agenda" ? agendaDays : 1) * n))
        }
        function setView(v) { searching = false; view = v }
        function moveDay(n) { day = Dates.iso(Dates.addDays(Dates.parse(day), n)) }
        Panes { id: panes; win: win }       // Tab: the view, or the sidebar's calendars
        function pickSource(i) { if (i >= 0 && i < sources.length) source = i }
        // A proposal of Claude's opens its card instead: it isn't an event yet, or what it would change
        function openEvent(e) {
            if (!e.proposal) { eventPanel.show(e); return }
            showClaude(true)
            claude.offers.showOffer(e.proposal.offer)
        }
        // d on a list's event (the agenda, a search): asks first, as the panel's Delete. A recurring one's this time, as
        // the panel picks first; every time is its panel's (→). A read-only calendar's opens its panel, which says why not
        function deleteEvent(e) {
            if (!e || e.proposal) return
            const cal = calendars.find(x => x.id === e.calendar)
            if (!cal || cal.read_only) eventPanel.show(e)
            else deleter.ask(e, e.recurring ? "this" : "")
        }
        // The new event panel on day, at hour:minute when a time was clicked. Only a calendar that isn't read-only takes
        // one: with none, say why rather than open a panel that can't save
        function newEvent(d, hour, minute) {
            if (!calendars.some(x => !x.read_only)) {
                say("No calendar here takes new events: the ICS ones are read only, and so is an account with read-only = yes.", false, true)
                return
            }
            if (d !== day) day = d
            editor.open(d, hour, minute)
        }
        // The colour picker for a calendar, or the one picked in the sidebar (⇧C): All calendars has none of its own
        function pickColor(cal) {
            const it = cal || sources[source]
            if (!it || !it.id) { say("Pick a calendar first (1–9 or Ctrl ↓), then ⇧C gives it a colour.", false, false); return }
            colorPicker.open(it)
        }
        // Saved by the picker: said with an Undo, which gives back the colour it had
        function colorSaved(r) {
            say(r.name + (!r.custom ? " has its own colour back" : r.color_name ? " is " + r.color_name + " now" : " is " + r.color + " now"),
                false, false, "Undo", () => colorUndo.run(r.id, r.previous))
        }
        // showEvent's event, opened once the read of its day brings it (or said to be gone, as the phone may have moved it)
        property var pending: null
        function showEvent(cal, uid, d) {
            const target = /^\d{4}-\d{2}-\d{2}$/.test(d) ? d : day
            pending = { calendar: cal, uid: uid, day: target }
            searching = false
            if (settingsPanel.visible) settingsPanel.close()   // it would cover the event
            if (target !== day) day = target    // a new range is read (load), and openPending follows the read
            if (!reader.running) openPending()  // the range was read already
        }
        function openPending() {
            if (!pending) return
            const p = pending
            pending = null
            const e = events.find(x => x.calendar === p.calendar && x.uid === p.uid && Dates.onDay(x, p.day))
            if (e) openEvent(e)
            else say("That event isn't on " + Regional.format(Dates.parse(p.day), "medium") + " any more.", false, true)
        }
        // ⏎ on a day: its first event
        function openFirst() { const list = byDay[day] || []; if (list.length) openEvent(list[0]) }

        // The search (/) in place of the view, its words given or as they were; Esc there comes back
        property bool searching: false
        function openSearch(text) {
            searching = true
            if (text) { searchView.text = text; searchView.search() }
            Qt.callLater(searchView.open)
        }
        function closeSearch() { searching = false; keys.forceActiveFocus() }
        // The keys back where they were once a panel closes: the search's results, or the view
        function refocus() { if (searching) searchView.focusList(); else keys.forceActiveFocus() }

        // A sync from the window (⌘R): the command's, which asks for a reload when it's done
        Process { id: syncer; command: [win.command, "sync"]; onExited: code => win.say(code === 0 ? "Synced" : "The sync didn't finish: calendar sync in a terminal says why", false, code !== 0) }
        function sync() { if (!syncer.running) { say("Syncing…", true); syncer.running = true } }

        // What just happened, at the top of the window (the kit's toast): seen where a line at the sidebar's foot wasn't
        function say(t, sticky, danger, action, run) { toast.show(t, { sticky: !!sticky, danger: !!danger, action: action, run: run }) }
        Process {
            id: colorUndo
            function run(id, value) { command = [win.command, "color", id, value]; running = true }
            onExited: code => { if (code === 0) win.reload() }
        }

        // The week's line for now, and today's circle, move along with the clock
        property date now: new Date()
        readonly property string today: Dates.iso(now)
        Timer { interval: 60000; running: true; repeat: true; onTriggered: win.now = new Date() }

        Shortcut { sequence: "Ctrl+R"; onActivated: win.sync() }
        // As n and /, from the search and the sidebar too
        Shortcut { sequences: ["Ctrl+N", "Meta+N"]; enabled: content.enabled && !win.claudeCovers; onActivated: win.newEvent(win.day) }
        Shortcut { sequences: ["Ctrl+F", "Meta+F"]; enabled: content.enabled && !win.claudeCovers; onActivated: win.openSearch("") }
        Shortcut { sequence: "Ctrl+Q"; onActivated: keep.quit() }
        // The toast's Undo (a colour, Claude's changes), or Claude's last changes once it has gone
        Shortcut { sequence: "Ctrl+Z"; onActivated: win.undo() }
        // Only while its toast shows: a ⌘Z later, meant for something else, mustn't take Claude's changes away
        function undo() { toast.act() }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.sidebarChoice = !win.sidebarShown }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: settingsPanel.visible ? settingsPanel.close() : settingsPanel.open() }
        // ⌘J: Claude (CalendarClaude.qml), every app's key: shows it, goes to it, and from there hides it
        Shortcut { sequences: ["Ctrl+J", "Meta+J"]; enabled: content.enabled; onActivated: claude.turn(win.claudeShown, on => win.showClaude(on)) }

        // Claude beside the calendar, as Notes' and Mail's: the sidebar makes way for it up to claudeSidebarMin
        property bool claudeShown: false
        readonly property int claudeSidebarMin: 1300
        readonly property bool claudeHere: claude.can && !claudeShown
        // Narrower than this it takes the whole window, as Mail's and Notes' in one pane
        readonly property bool claudeCovers: claudeShown && width < 720
        readonly property bool claudeAsks: claude.ask !== null
        function showClaude(on) {
            claudeShown = on
            if (on) Qt.callLater(claude.takeKeys); else refocus()
        }
        // A question before a change (a shared calendar's): the kit's AppConfirm, then(ok)
        function confirm(question, action, then) { asker.then = then; asker.question = question; asker.action = action; asker.visible = true }

        readonly property int sidebarMin: 820
        property var sidebarChoice: null    // ⌘B's, over what the width says
        readonly property bool sidebarShown: sidebarChoice !== null ? sidebarChoice : width >= (claudeShown ? claudeSidebarMin : sidebarMin)

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }

            AppSidebar {
                Layout.preferredWidth: win.width < 900 ? 168 : 208
                visible: win.sidebarShown && !win.claudeCovers
                c: win.look
                title: "Calendar"
                headerHeight: 2 * 18 + win.headerHeight
                // The logo as Tasks' (#3977): 19 px, its top 2 px over the page's line (c.top), the rows under it as there
                titleSize: 19
                titleY: c.top - (c.compact ? 0 : 2) - 2
                FontMetrics { id: name17; font.family: win.look.mono; font.pixelSize: 17; font.weight: Font.Bold }
                contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
                bottomMargin: 24
                Repeater {
                    model: win.sources
                    delegate: AppNavRow {
                        id: nav
                        required property var modelData
                        required property int index
                        c: win.look
                        // A calendar's row: its colour inside a ring. The glyph's "circle" only keeps the name's place,
                        // unseen: its ring sits off its text box's centre by a fraction of a pixel, so a dot centred on
                        // the box looked shifted up and left (#5235). Ring and dot are drawn here as one instead.
                        glyph: modelData.id ? "circle" : "calendar-days"
                        glyphColor: modelData.id ? "transparent" : selected ? win.look.accent : win.look.dim
                        label: modelData.name
                        selected: index === win.source
                        active: panes.inSidebar && keys.activeFocus
                        onClicked: win.pickSource(index)
                        Rectangle {
                            visible: nav.modelData.id !== ""
                            // Even sizes and whole-pixel places, so the dot is centred exactly at any scale
                            width: 14; height: 14; radius: 7
                            x: Math.round(nav.glyphItem.x + (nav.glyphItem.width - width) / 2)
                            y: Math.round((nav.height - height) / 2)
                            color: "transparent"
                            border.width: 1
                            border.color: nav.selected ? win.look.accent : win.look.dim
                            Rectangle {
                                anchors.centerIn: parent
                                width: 8; height: 8; radius: 4
                                color: nav.modelData.color || "transparent"
                            }
                        }
                        // Its colour (#2031): a right click, or the palette under the pointer, as Mail's gear shows
                        TapHandler {
                            enabled: nav.modelData.id !== ""
                            acceptedButtons: Qt.RightButton
                            onTapped: win.pickColor(nav.modelData)
                        }
                        AppIconButton {
                            visible: nav.modelData.id !== "" && (nav.hovered || hovered)
                            anchors.right: parent.right; anchors.rightMargin: 4; anchors.verticalCenter: parent.verticalCenter
                            c: win.look
                            glyph: "palette"; hoverColor: c.sel
                            tip: "Colour"; keys: "⇧C"; tipAlign: "right"
                            onClicked: win.pickColor(nav.modelData)
                        }
                    }
                }
                Item { Layout.fillHeight: true }
            }

            ColumnLayout {
                visible: !win.claudeCovers
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0
                Header {
                    Layout.fillWidth: true
                    // As far from both edges, Today as New; over the list of days (a narrow window), with the list's edges
                    // Tasks' room (#3977): the page's sides, and the buttons' middle where Tasks' are, level with the
                    // sidebar's logo
                    Layout.leftMargin: keys.narrow ? 12 : c.pad; Layout.rightMargin: keys.narrow ? 12 : c.pad
                    Layout.topMargin: c.top - (c.compact ? 0 : 2) - 2      // the sidebar's logo's titleY
                    // As high as the buttons (AppButton's large 36)
                    Layout.preferredHeight: 36
                    // Over the divider and the view that come after it, which would otherwise draw over its buttons' tips
                    z: 1
                    app: win
                    c: win.look
                }
                // No line under the header (#3977, as Tasks'): the calendar's own lines start below it
                Item { Layout.fillWidth: true; Layout.preferredHeight: 18 }

                SearchView {
                    id: searchView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: win.searching
                    app: win
                    c: win.look
                    onClosed: win.closeSearch()
                }
                FocusScope {
                    id: keys
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: !win.searching
                    focus: true
                    Keys.onPressed: e => {
                        const k = e.key
                        win.look.moved(e)
                        if (win.cheats && k !== Qt.Key_Question && sheet.modifierKeys.indexOf(k) < 0) win.cheats = false
                        const ctrl = e.modifiers & Qt.ControlModifier
                        const shift = e.modifiers & Qt.ShiftModifier
                        // ⌘ with a letter is the window's (⌘J Claude's): never the plain letter here
                        if (e.modifiers & Qt.MetaModifier && k !== Qt.Key_Backspace || ctrl && k >= Qt.Key_A && k <= Qt.Key_Z) return
                        // The agenda's list takes the arrows and ⏎; PgUp PgDn [ ] page its days as the other views'
                        if (panes.pressed(e)) { e.accepted = true; return }
                        if (!panes.inSidebar && win.view === "agenda" && (!ctrl || k === Qt.Key_Backspace) && agenda.key(e)) { e.accepted = true; return }
                        if (ctrl && k === Qt.Key_Down) win.pickSource(win.source + 1)
                        else if (ctrl && k === Qt.Key_Up) win.pickSource(win.source - 1)
                        else if (k === Qt.Key_Left || k === Qt.Key_H) win.moveDay(-1)
                        else if (k === Qt.Key_Right || k === Qt.Key_L) win.moveDay(1)
                        else if (k === Qt.Key_Up || k === Qt.Key_K) win.moveDay(-7)
                        else if (k === Qt.Key_Down || k === Qt.Key_J) win.moveDay(7)
                        else if (k === Qt.Key_PageUp || k === Qt.Key_BracketLeft) win.page(-1)
                        else if (k === Qt.Key_PageDown || k === Qt.Key_BracketRight) win.page(1)
                        else if (k === Qt.Key_T) win.pickDay(Dates.iso(new Date()))
                        // The views on ⇧: d deletes and the other letters stay free, as in Nightdrive's other apps (#4097)
                        else if (shift && k === Qt.Key_M) win.view = "month"
                        else if (shift && k === Qt.Key_W && !ctrl) win.view = "week"
                        else if (shift && k === Qt.Key_D && !ctrl) win.view = "day"
                        else if (shift && k === Qt.Key_A && !ctrl) win.view = "agenda"
                        else if (k === Qt.Key_Slash || e.text === "/") win.openSearch("")
                        else if (k === Qt.Key_N && !ctrl) win.newEvent(win.day)
                        else if (shift && k === Qt.Key_C && !ctrl) win.pickColor(null)
                        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_O) win.openFirst()
                        else if (k === Qt.Key_Question) win.cheats = !win.cheats
                        else if (k >= Qt.Key_1 && k <= Qt.Key_9 && !ctrl) win.pickSource(k - Qt.Key_1)
                        else return
                        e.accepted = true
                    }
                    // Narrower than this the grids' cells can't hold a word (#2025): the days as a list instead. Not the
                    // day view's: its one column has the room at any width
                    readonly property bool narrow: width < 500
                    readonly property bool listed: narrow && win.view !== "day" && win.view !== "agenda"
                    DayList {
                        anchors.fill: parent
                        anchors.margins: 12; anchors.topMargin: 8
                        visible: keys.listed
                        app: win
                        c: win.look
                    }
                    MonthView {
                        anchors.fill: parent
                        // The grids reach the edges: the week numbers and the hours give the left its room (Jari 2.11.)
                        anchors.topMargin: 4
                        visible: win.view === "month" && !keys.listed
                        app: win
                        c: win.look
                    }
                    HoursView {
                        anchors.fill: parent
                        anchors.topMargin: 4
                        visible: win.view === "week" && !keys.listed
                        days: win.weekDays
                        app: win
                        c: win.look
                    }
                    HoursView {
                        anchors.fill: parent
                        anchors.topMargin: 4
                        visible: win.view === "day"
                        days: [win.day]
                        app: win
                        c: win.look
                    }
                    AgendaList {
                        id: agenda
                        anchors.fill: parent
                        anchors.margins: 12; anchors.topMargin: 8
                        visible: win.view === "agenda"
                        app: win
                        c: win.look
                        groups: win.agendaGroups
                        active: keys.activeFocus
                        empty: win.calendars.length ? "Nothing in the " + win.agendaDays + " days from " + Regional.format(Dates.parse(win.day), "medium") + "." : ""
                        // A new page of days starts at its first event
                        Connections { target: win; function onDayChanged() { agenda.current = 0; agenda.positionViewAtBeginning() } }
                    }
                    Text {
                        visible: win.loaded && win.calendars.length === 0
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 80, 460)
                        horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                        text: "No calendars yet. Calendar reads the iCloud account you set up in Contacts, and a Google calendar by its private address (calendar subscribe). Calendar's README has the steps."
                        color: c.dim; font.family: c.font; font.pixelSize: Theme.size.small
                    }
                }
            }

            // A card with room around it, as Notes' and Mail's; the whole window when it is narrow
            CalendarClaude {
                id: claude
                visible: win.claudeShown && can
                Layout.fillWidth: win.claudeCovers
                Layout.preferredWidth: win.claudeCovers ? -1 : Math.round(Math.min(440, Math.max(300, win.width * 0.36)))
                Layout.fillHeight: true
                Layout.margins: 14
                win: win
                c: win.look
                toast: toast
                onHide: win.showClaude(false)
                onLeave: win.refocus()
                // Asked while it is hidden: said once, and the button says it until it is answered
                onAskChanged: if (ask && !win.claudeShown) win.say("Claude asks you something", false, false, "Answer", () => win.showClaude(true))
            }
        }

        AppConfirm {
            id: asker
            property var then: null
            behind: content
            c: win.look
            visible: false
            detail: "Accepting it changes what they see too."
            glyph: "check"
            onAnswered: ok => { visible = false; const t = then; then = null; if (t) t(ok); win.refocus() }
        }

        ColorPicker {
            id: colorPicker
            behind: content
            c: win.look
            app: win
            onClosed: win.refocus()
        }
        EventPanel {
            id: eventPanel
            behind: content
            c: win.look
            app: win
            onClosed: win.refocus()
            onEditRequested: (ev, scope) => editor.edit(ev, scope)
            onDeleteRequested: (ev, scope) => deleter.ask(ev, scope)
        }
        EventDelete {
            id: deleter
            behind: content
            c: win.look
            app: win
            onClosed: win.refocus()
            // As the editor's: this window may not be the one `calendar delete` asks to reload
            onDeleted: r => {
                win.reload()
                win.say("Deleted: " + r.title + (r.synced ? "" : ". The next sync takes it from the server."))
            }
        }
        SettingsPanel {
            id: settingsPanel
            behind: content
            c: win.look
            app: win
            signIn: google.signIn
            onClosed: win.refocus()
            onAddGoogle: names => google.add(names)
            onRemoveGoogle: a => google.remove(a)
        }
        // A Google account's sign-in, its Add panel and its removal, for Settings
        GooglePanels { id: google; win: win; behind: content; settings: settingsPanel }
        EventEditor {
            id: editor
            behind: content
            c: win.look
            app: win
            onClosed: win.refocus()
            // The window shows it at once: `calendar add` asks a running Calendar to reload, but this one may have been
            // started apart from the command (qs -p), so reload here too
            onSaved: (ev, edited) => {
                win.reload()
                win.say((edited ? "Saved in " : "Added to ") + ev.calendar_name + ": " + ev.title
                        + (ev.synced ? "" : ". The next sync takes it to the server."))
            }
        }

        property alias cheats: sheet.shown
        KeySheet {
            id: sheet
            c: win.look
            groups: [
                { title: "Calendar", keys: [["← →  h l", "Previous, next day"], Shared.like("move", "↑ ↓  k j", "A week back, on"), ["PgUp PgDn  [ ]", "Previous, next month, week, day, agenda's days"],
                                           ["t", "Today"], ["⇧M  ⇧W  ⇧D  ⇧A", "Month, week, day, agenda"], Shared.like("open", "o  ⏎", "Open the day's first event"), Shared.line("new", "New event"), Shared.line("search"), Shared.like("panes", "Tab  ⇧Tab", "To the sidebar, and back (j k there pick a calendar)")] },
                { title: "Agenda, search", keys: [Shared.line("move", "Previous, next event"), Shared.line("ends"), Shared.like("open", "o  ⏎", "Open it"), Shared.like("delete", "d  Del  ⌫  ⌘⌫", "Delete it (asks first; a recurring one: this time)"), Shared.like("search", "/", "To the search's words"), Shared.line("close", "Leave the search")] },
                { title: "Window", keys: [Shared.line("stepView", "Previous, next calendar"), Shared.line("views", "A calendar of the sidebar"), ["⇧C", "The calendar's colour"], Shared.line("reload", "Sync now"), Shared.line("sidebar", "Hide or show the sidebar"), Shared.line("settings", "Settings: reminders, Google accounts"), Shared.line("help"), Shared.line("quit")] },
                { title: "An event", keys: [["j", "Join its meeting (Teams, Meet, Zoom…)"], ["e", "Edit it"], Shared.like("delete", "d  Del  ⌫", "Delete it (asks first)"), ["← →", "A recurring one: this time, every time"], Shared.like("close", "Esc  ⏎", "Close it")] },
                { title: "Claude", keys: [Shared.line("claude", "Plan with Claude, or hide it"), ["⇧Tab", "To its proposals: ↑ ↓ a change, ⏎ accept, d drop"]] },
                { title: "New or edited event", keys: [["⏎  Ctrl ⏎", "Save it"], ["Tab", "The next field"], ["← →", "Another calendar"], ["Space", "All day, on or off"], ["↓", "A day's month to pick from"], Shared.line("close", "Leave it")] }
            ]
        }
        // Last, so it shows over the panels too
        AppToast { id: toast; c: win.look }
    }
    // Where the window is, over a reload on save (#4178), and an event being written, over anything (#5048)
    CalendarKeep { id: keep; win: win; eventPanel: eventPanel; searchView: searchView; editor: editor }
    // What is written to Claude and not sent, on disk until it is (#5048); the editor's draft has the window's way out
    AppDraft {
        name: "calendar-claude"
        ipc: false
        value: claude.unsent
        put: saved => { claude.putBack(saved); return true }
        leave: () => keep.quit()
        onFailed: why => win.say(why, false, true)
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}

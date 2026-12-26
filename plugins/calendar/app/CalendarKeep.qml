import QtQuick
import Quickshell
import qs.kit

// Where Calendar is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the view and its day, the
// calendar picked, the sidebar and Claude as shown, the event open, the agenda's or the search's event picked, the
// search with its words and the keys in it, and the scroll. After the user closed the window only the calendar picked
// stays, on this month. A day that was today is the new today at the next start.
// Over Quickshell's reload on save (#4178) also an event being written in the editor, typed and all. A Scope beside the
// window: a reload reaches a PersistentProperties there, not inside a window.
// And an event being written over the window's end too, a crash or a kill (#5048, the kit's AppDraft): the next window
// opens the editor with it. quit() is the window's way out, with the last words on the disk.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var eventPanel      // EventPanel
    required property var searchView      // SearchView
    required property var editor          // EventEditor
    required property var agenda          // AgendaList
    required property var dayList         // DayList
    required property bool listed         // the days as a list, in a narrow window
    required property var weekHours       // HoursView
    required property var dayHours        // HoursView

    property var kept: null
    // An event on its way to the calendar is waited for (the window is gone by then), as it may be written already and
    // only its sync to the server left: kept as not saved, it came back to be added twice.
    // draft.closing says so meanwhile, over a reload too
    property bool resumed: false
    function close() { place.close() }
    function leave() { place.leave() }
    function quit() { if (editor.busy) draft.closing = true; else draft.quit() }
    Connections { target: root.editor; enabled: draft.closing; function onBusyChanged() { Qt.callLater(draft.quit) } }
    Timer { running: draft.closing; interval: 30000; onTriggered: draft.quit() }

    AppDraft {
        id: draft
        name: "calendar"
        wait: !place.live
        leave: () => { root.leave(); root.quit() }
        value: root.editor.changed ? root.editor.form : null
        ready: root.win.loaded && !root.editor.shown && !root.eventPanel.shown
        put: (form, reloaded) => {
            if (reloaded && root.resumed) return true   // the place below gave it back, and Esc may have closed it since
            if (root.editor.shown) return false
            root.editor.resume(form)
            root.win.say("Not saved last time: " + (form.texts[0] || "an event without a title") + ". Here it is again.")
            return true
        }
        onFailed: why => root.win.say(why, false, true)
    }

    // The list there is: a search's results, the agenda, or a narrow window's days. The grids have none
    readonly property var list: win.searching ? searchView.list : win.view === "agenda" ? agenda : dayList
    KeepScroll {
        id: scroll
        view: root.list
        ids: root.list === root.dayList ? root.dayList.days : root.list.rows.map(r => r.event ? r.day + " " + r.event.uid + " " + r.event.start : r.day)
        of: root.win.searching ? "/" + root.searchView.query : root.win.view + " " + root.win.day
    }

    // The calendar picked, by its id, as soon as the calendars are read: also after a start so slow that the rest was
    // given up on. Until then it is still the kept one's, or that start would write All calendars over it
    readonly property string sourceId: !win.loaded && kept ? kept.source || "" : (win.sources[win.source] || {}).id || ""
    Connections { target: root.win; function onLoadedChanged() { root.pickSource() } }
    function pickSource() {
        const i = kept && win.loaded ? win.sources.findIndex(s => s.id === kept.source) : -1
        if (i >= 0) win.source = i
    }

    AppPlace {
        id: place
        name: "calendar"
        wait: true
        rest: ({ source: root.sourceId })
        state: {
            const w = root.win, e = root.eventPanel.shown ? root.eventPanel.event : null
            // A search put back whose results are still to come: what it is to stand on
            const due = w.searching ? root.searchView.resumeAt : null
            const at = due || (w.searching || w.view === "agenda" ? root.list.currentEvent : null)
            const hours = w.view === "week" ? root.weekHours : w.view === "day" ? root.dayHours : null
            return {
                view: w.view, day: w.day, today: w.day === w.today, source: root.sourceId,
                sidebar: w.sidebarChoice, claude: w.claudeShown,
                // By its own day: an event of the month may be on another than the one picked
                event: e ? { calendar: e.calendar, uid: e.uid, day: e.start.slice(0, 10) } : due && due.open ? due : null,
                at: at ? { uid: at.uid, start: at.start, n: root.list.current } : null,
                scroll: w.searching || w.view === "agenda" || root.listed ? scroll.place : null,
                hour: hours ? Math.round(hours.topHour * 1000) / 1000 : -1,
                searching: w.searching, query: root.searchView.text, inField: root.searchView.inField,
                cursor: root.searchView.cursor
            }
        }
        more: ({ form: root.editor.form })
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            const w = root.win
            root.pickSource()
            w.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            w.claudeShown = !!k.claude
            w.view = k.view || "month"
            if (!k.today) w.day = k.day || w.day
            if (k.hour >= 0) for (const h of [root.weekHours, root.dayHours]) h.resume(k.hour)
            if (k.searching) {
                // Its words; searched once the calendar is picked, as the results' numbers are that calendar's (finish)
                w.openSearch("")
                root.searchView.text = k.query
                Qt.callLater(() => {
                    if (k.inField) root.searchView.cursor = Math.min(k.cursor || 0, k.query.length)
                    else root.searchView.list.forceActiveFocus()        // its results are still to come
                })
            }
            // An event open over the view, once its range is read. Not yesterday's over the new today, which may not have it
            else if (k.event && (!k.today || k.day === w.day)) { w.pending = k.event; if (w.range === w.eventsRange) w.openPending() }
            if (k.form) Qt.callLater(() => { root.editor.resume(k.form); root.resumed = true })
        }
    }
    // The agenda's event and the scroll, with the range's events
    readonly property bool read: win.loaded && win.eventsRange !== "" && win.eventsRange === win.range
    onReadChanged: Qt.callLater(putBack)
    function putBack() {
        if (!kept || place.live || !read) return
        const k = kept, w = win
        if (!k.searching && k.view === "agenda" && k.at) {
            const r = agenda.rows.find(x => x.event && x.event.uid === k.at.uid && x.event.start === k.at.start)
            agenda.current = r ? r.n : Math.max(0, Math.min(k.at.n, agenda.eventCount - 1))
        }
        if (!k.searching) scroll.resume(k.scroll)
        finish()
    }
    function finish() {
        if (place.live) return
        for (const h of [weekHours, dayHours]) h.resumed()
        if (kept.searching && kept.query) {
            if (kept.at) searchView.resumeAt = { uid: kept.at.uid, start: kept.at.start, open: !!kept.event }
            searchView.search()
            scroll.resume(kept.scroll)
        }
        place.done()
    }
    // Something else asked for (`calendar show`, a reminder's Open), perhaps before it was back: that is where the user
    // is, and an event open from the last time doesn't cover it
    function drop() {
        if (eventPanel.shown) eventPanel.close()
        win.asked = null
        if (!kept || place.live) return
        win.pending = null
        searchView.resumeAt = null
        scroll.held = null
        for (const h of [weekHours, dayHours]) h.resumed()
        kept = { source: kept.source }      // the sidebar's calendar comes all the same
        Qt.callLater(putBack)
    }
    Timer { interval: 4000; running: root.kept !== null && !place.live; onTriggered: root.finish() }
}

import QtQuick
import Quickshell
import qs.kit

// Where Calendar is, kept over Quickshell's reload on save (#4178, the kit's AppKeep): the view and its day, the
// calendar picked, the sidebar as shown, the event open, the search with its words and the keys in it, and an event
// being written in the editor, typed and all. Without it a reload opened this month again with nothing open. A Scope
// beside the window: a reload reaches a PersistentProperties there, not inside a window.
// And an event being written over the window's end too, a crash or a kill (#5048, the kit's AppDraft): the next window
// opens the editor with it. quit() is the window's way out, with the last words on the disk.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var eventPanel      // EventPanel
    required property var searchView      // SearchView
    required property var editor          // EventEditor

    property var kept: null
    // An event on its way to the calendar is waited for (the window is gone by then), as it may be written already and
    // only its sync to the server left: kept as not saved, it came back to be added twice.
    // draft.closing says so meanwhile, over a reload too
    property bool resumed: false
    function quit() { if (editor.busy) draft.closing = true; else draft.quit() }
    Connections { target: root.editor; enabled: draft.closing; function onBusyChanged() { Qt.callLater(draft.quit) } }
    Timer { running: draft.closing; interval: 30000; onTriggered: draft.quit() }

    AppDraft {
        id: draft
        name: "calendar"
        wait: !keep.live
        leave: () => root.quit()
        value: root.editor.changed ? root.editor.form : null
        ready: root.win.loaded && !root.editor.shown && !root.eventPanel.shown
        put: (form, reloaded) => {
            if (reloaded && root.resumed) return true   // keep below gave it back, and Esc may have closed it since
            if (root.editor.shown) return false
            root.editor.resume(form)
            root.win.say("Not saved last time: " + (form.texts[0] || "an event without a title") + ". Here it is again.")
            return true
        }
        onFailed: why => root.win.say(why, false, true)
    }

    AppKeep {
        id: keep
        name: "calendar"
        wait: true
        state: {
            const w = root.win, e = root.eventPanel.shown ? root.eventPanel.event : null
            return {
                view: w.view, day: w.day, source: (w.sources[w.source] || {}).id || "", sidebar: w.sidebarChoice,
                event: e ? { calendar: e.calendar, uid: e.uid, day: w.day } : null,
                searching: w.searching, query: root.searchView.text, inField: root.searchView.inField,
                cursor: root.searchView.cursor, form: root.editor.form
            }
        }
        onLoaded: k => {
            if (!k) { done(); return }
            root.kept = k
            const w = root.win
            w.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            w.view = k.view || "month"
            w.day = k.day || w.day
            if (k.searching) {
                w.openSearch(k.query)
                Qt.callLater(() => {
                    if (k.inField) root.searchView.cursor = Math.min(k.cursor || 0, k.query.length)
                    else root.searchView.focusList()
                })
            }
            // An event open over the view; one opened from the search's results stays closed (its day may not be the
            // view's, and showEvent ends the search)
            else if (k.event) w.showEvent(k.event.calendar, k.event.uid, k.event.day)
            if (k.form) Qt.callLater(() => { root.editor.resume(k.form); root.resumed = true })
        }
    }
    // The calendar picked, by its id, once the calendars are read
    Connections {
        target: root.win
        enabled: root.kept !== null && !keep.live
        function onCalendarsChanged() {
            const i = root.win.sources.findIndex(s => s.id === root.kept.source)
            if (i >= 0) root.win.source = i
            keep.done()
        }
    }
    Timer { interval: 4000; running: root.kept !== null && !keep.live; onTriggered: keep.done() }
}

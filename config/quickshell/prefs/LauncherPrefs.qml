import Quickshell
import qs

// The launcher's own settings, the shared settings' launcher.json ({ fuzzy, shortcuts, deck, comma, contacts, notes,
// calendar, maps }), watched, so the launcher and the Settings window follow each other, and carried by sync.
// Missing = on; deck (the music player's albums and artists in the search), comma (the calculator's decimal comma) and
// calendar (the next events) only when asked for: events rarely are what one searches the launcher for (#5313).
Scope {
    id: p
    readonly property var values: {
        const v = store.values
        return { fuzzy: v.fuzzy !== false, shortcuts: v.shortcuts !== false, deck: v.deck === true, comma: v.comma === true,
                 contacts: v.contacts !== false, notes: v.notes !== false, calendar: v.calendar === true, maps: v.maps !== false }
    }
    function set(key, on) { store.set({ [key]: on }) }
    NdSettings { id: store; area: "launcher" }
}

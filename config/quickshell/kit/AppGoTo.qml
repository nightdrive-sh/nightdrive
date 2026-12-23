import QtQuick

// ⌘K, Go to (#5819; Tasks' #3881 and Chat's #5208 before it): the kit's menu in the window's middle, over the named
// places the app's sidebar has (Home's groups). A few letters narrow it, ⏎ goes, Esc or ⌘K again closes it and the keys
// go back where they were, a text field too.
//
//   AppGoTo { id: goTo; c: win.look; placeholder: "Go to a group"; places: () => rows; onPicked: place => … }
//   AppKeys { …; goTo: goTo }            ⌘K and Ctrl+K, from anywhere in the window
//
// places gives AppMenu's rows, asked anew each time it opens, in the order the app wants them: the sidebar's own, or
// what one is likely going to first (Chat: the unread, then the most recent). A row the app reads its place from may hold
// anything more ({ text, glyph, id }); one with whenTyped shows only once something is typed: things there are too many
// of to list (Home's lights, after its groups). AppMenu's typed works here too, for what isn't among the rows at all
// (Tasks: a task by its number). The app puts the keys where it went in onPicked; left alone, they go back.
AppMenu {
    id: root
    property var places: () => []
    placeholder: "Go to"
    menuWidth: 360
    function show() { if (shown) close(); else open(null, places()) }
    // The window's own ⌘K is off while an app holds its keys under a menu (Home); the field's would delete to the line's end
    keyFilter: e => {
        const mods = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.ShiftModifier | Qt.AltModifier)
        if (e.key !== Qt.Key_K || mods !== Qt.ControlModifier && mods !== Qt.MetaModifier) return
        if (!e.isAutoRepeat) close()
        e.accepted = true
    }
}

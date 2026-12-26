import QtQuick

// A part of the window made when it is first used, not at the app's start (#6049): a panel, a right click's menu. What is made
// stays, so only its first opening pays for it. It becomes a child of the window's content (`under`) as if written
// there, with no Loader in between: that is a focus scope, which would hold the keys after a panel in it has closed.
//
//     AppLater { id: settings; under: content.parent; SettingsPanel { c: win.look; … } }
//     settings.made().open()                             // to use it
//     settings.item && settings.item.visible             // to ask of it: null while it isn't made
//
// An id outside with the name of a property of the part's (`lookup: lookup`, AppPanel's `content`) is that property in
// there: give it through the window (`win.look`).
// It comes over what is under it already; what has to stay over it (the toast, the key sheet) has a `z`.
QtObject {
    id: root
    required property Item under
    default property Component part
    property Item item: null
    function made() {
        if (!item) item = part.createObject(under)
        return item
    }
}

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
// A big part is better given by its file, which isn't even compiled before its first use (#6050). What it gets is written
// out here, so an id in it is this file's; Qt.binding for what changes:
//
//     AppLater { id: page; under: content; file: Qt.resolvedUrl("Page.qml")
//                given: () => ({ c: win.look, view: Qt.binding(() => win.view) })
//                onCame: page => page.closed.connect(win.keysBack) }
//
// It comes over what is under it already; what has to stay over it (the toast, the key sheet) has a `z`.
QtObject {
    id: root
    required property Item under
    default property Component part: null
    property url file
    property var given: () => ({})
    property Item item: null
    signal came(Item item)              // made just now, before it is used
    function made() {
        if (item) return item
        const what = part || Qt.createComponent(file)
        const it = what.createObject(under, given())
        if (!it) console.error("AppLater:", file, what.errorString())
        item = it
        if (it) came(it)
        return it
    }
}

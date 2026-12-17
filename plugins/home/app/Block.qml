import QtQuick
import "Page.js" as Page

// A block in its place on the page: made from its type's own file, with the parts every one of them takes. The page finds
// it by its key (RoomPage.placed), and the keys act through it (activate, step).
Item {
    id: root
    required property Item page          // RoomPage
    required property var block
    property bool card: false
    property bool grounded: false        // a row on a page with cards: it has their ground (BlockFrame)
    readonly property string key: block.id
    readonly property QtObject c: page.c
    readonly property bool known: Page.known(page.store.types, block)
    readonly property bool group: known && block.type === "lights"
    readonly property bool open: group && Page.isOpen(page.open, key)
    readonly property Item face: !loader.item ? root : group ? loader.item.face : loader.item
    readonly property var part: loader.item
    opacity: page.lifted === key ? 0.35 : 1      // dragged: the chip by the pointer stands for it
    implicitHeight: loader.item ? loader.item.implicitHeight : 52
    height: loader.item ? loader.item.height : 52

    readonly property var files: ({ light: "LightBlock.qml", lights: "LightsBlock.qml", "switch": "SwitchBlock.qml", button: "ButtonBlock.qml",
        slider: "SliderBlock.qml", climate: "ClimateBlock.qml", sensor: "SensorBlock.qml", cover: "CoverBlock.qml", lock: "LockBlock.qml" })
    // Picked shows only while the keys are on the page: with them in the sidebar the page's first block, picked as it
    // came, stood lit as if the keys were there (#5099)
    Loader {
        id: loader
        Component.onCompleted: setSource(root.known ? root.files[root.block.type] : "UnknownBlock.qml", {
            c: root.c, store: root.page.store, room: root.page.room, block: root.block, card: Qt.binding(() => root.card), grounded: Qt.binding(() => root.grounded),
            selected: Qt.binding(() => root.page.active && root.page.key === root.key), active: Qt.binding(() => root.page.active && root.page.key === root.key) })
        onLoaded: {
            item.width = Qt.binding(() => root.width)       // after it is made: AppRow has a width of its own
            if (!root.group) return
            item.open = Qt.binding(() => root.open)
            item.active = Qt.binding(() => root.page.active)
            item.pickedMember = Qt.binding(() => root.page.key.startsWith(root.key + "/") ? root.page.key.slice(root.key.length + 1) : "")
        }
    }
    Connections {
        target: loader.item
        ignoreUnknownSignals: true
        function onClicked() { root.page.picked(root.key) }
        function onMenuAsked(at) { root.page.menuAsked(at) }
        function onColourAsked(id) { root.page.colourAsked(id || root.block.entity) }
        function onOpenToggled() { root.page.toggleOpen(root.key) }
        function onCarried(phase, at) { root.page.carried(root.key, phase, at) }
        function onMemberClicked(id) { root.page.picked(Page.memberKey(root.block, id)) }
        function onMemberMenuAsked(id, at) { root.page.menuAsked(at) }
    }
    Component.onCompleted: page.placed[key] = root
    Component.onDestruction: if (page.placed[key] === root) delete page.placed[key]
}

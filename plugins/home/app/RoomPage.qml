import QtQuick
import qs
import qs.kit

// A room's page: its name, how many of its lights are on, All on / All off and Add light at the right, and its lights
// as rows (LightRow). The keys are shell.qml's; this page moves the list's place and says what is picked.
Item {
    id: page
    required property QtObject c
    required property QtObject store
    property var room: null
    property int index: 0                 // the picked light
    property bool active: false           // the keys are in the list, not the sidebar
    signal addLight()
    signal picked(int i)                  // a row clicked: the keys come here
    readonly property var lights: room ? room.lights : []
    readonly property var current: lights.length ? lights[Math.max(0, Math.min(lights.length - 1, index))] : null
    readonly property int onCount: room ? store.onCount(room) : 0

    AppPageHeader {
        id: head
        width: parent.width
        c: page.c
        title: page.room ? page.room.name : ""
        subtitle: !page.room ? "" : !page.lights.length ? "No lights yet"
                : page.onCount === 0 ? (page.lights.length === 1 ? "Off" : "All " + page.lights.length + " off")
                : page.onCount + " of " + page.lights.length + " on"
        AppButton {
            visible: page.lights.length > 0
            c: page.c; large: true
            glyph: "power"; label: page.width < 480 ? "" : page.onCount ? "All off" : "All on"
            compact: page.width < 480
            tip: page.onCount ? "Turn the room's lights off" : "Turn the room's lights on"; keys: "a"
            onClicked: page.store.switchRoom(page.room)
        }
        AppButton {
            visible: !!page.room
            c: page.c; large: true; strong: page.room && !page.lights.length
            glyph: "plus"; label: page.width < 480 ? "" : "Add light"
            compact: page.width < 480
            tip: "A light from Home Assistant"; keys: "n"
            onClicked: page.addLight()
        }
    }

    ListView {
        id: list
        TouchScroll { view: list }
        anchors.top: head.bottom; anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.left: parent.left; anchors.right: parent.right
        anchors.leftMargin: page.c.pad; anchors.rightMargin: page.c.pad
        clip: true
        spacing: 2
        bottomMargin: 12
        model: page.lights
        currentIndex: page.index
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 0
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        delegate: LightRow {
            required property var modelData
            required property int index
            width: ListView.view.width
            c: page.c
            entry: modelData
            label: page.store.nameOf(page.room, modelData)
            light: page.store.stateOf(modelData.id)
            missing: !!page.store.gone[modelData.id]
            selected: index === page.index
            active: page.active && index === page.index
            onClicked: page.picked(index)
            onToggled: page.store.toggle(modelData.id)
            onDimmed: p => page.store.setBright([modelData.id], p)
        }
    }

    AppEmpty {
        anchors.centerIn: parent
        c: page.c
        visible: !!page.room && !page.lights.length
        title: "No lights in " + (page.room ? page.room.name : "this room") + "."
        text: "Press n to add one from Home Assistant."
    }
}

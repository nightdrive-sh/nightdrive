import QtQuick
import QtQuick.Effects
import qs

// A device drawn from its file (../devices): the body, what is only drawn on it (its display, its keys) and its controls,
// all in thousandths of the drawing's width (unit), so it scales as one to the room it has. The
// picked control has a frame, dimmer while the keys are elsewhere.
Item {
    id: root
    required property QtObject c
    required property var store
    required property var device
    property string picked: ""
    property bool hasKeys: false          // the keys are on the drawing (Tab moves them)
    readonly property string where: store.state(device.id)
    readonly property bool away: where === "owner"         // its owner has it: the actions wait
    readonly property var live: store.held(device.id) ? store.live[device.id] : ({})
    // A game controller has its actions' words beside it; without the room for them only its middle (core) is drawn
    readonly property bool beside: !!device.core && Math.min(width / device.w, height / device.h) >= 0.72
    readonly property real wide: device.core && !beside ? device.core[1] : device.w
    readonly property real unit: Math.max(0.1, Math.min(width / wide, height / device.h, 1.35))
    readonly property bool small: unit < 0.72               // too small for the actions' names: their icons
    signal clicked(string id)

    // The device's own look: dark plastic and its print, the same whatever the desktop's theme
    readonly property color bodyTop: "#24242d"
    readonly property color bodyFoot: "#17171d"
    readonly property color hollow: "#101015"
    readonly property color edge: "#34343f"
    readonly property color track: "#3a3a47"
    readonly property color cap: "#3b3a46"
    readonly property color capTop: "#55535f"
    readonly property color capFoot: "#35343e"
    readonly property color buttonTop: "#34343f"
    readonly property color buttonFoot: "#2a2a33"
    readonly property color padOff: "#3a3944"
    readonly property color printed: "#a29daf"
    readonly property color words: "#c9c3d3"
    readonly property color bright: "#ffffff"
    readonly property color red: "#ff6b7c"
    readonly property color shine: Qt.rgba(1, 1, 1, 0.08)

    // One clock for every pad that asks for you, so they blink together; it stands still with none
    property bool blink: false
    readonly property bool asks: Object.values(live.pads || {}).some(p => p.pulse)
    Timer { interval: 700; repeat: true; running: root.asks && root.visible; onTriggered: root.blink = !root.blink; onRunningChanged: root.blink = false }

    // The display on the device: what was used last and where it stands, or who has the device
    readonly property var said: {
        if (away) return [(live.owner || store.live[device.id].owner), "has it"]
        if (where === "off") return ["Nightdrive", "Off"]
        if (where !== "held") return ["Nightdrive", "Not connected"]
        const id = (live.touched || [0, ""])[1], e = id ? store.entry(device.id, id) : null
        const control = device.controls.find(x => x.id === id)
        if (!control) return ["Nightdrive", "Ready"]
        if (!e) return [control.name, "No action"]
        const level = store.levels[e.action]
        return [e.short, control.for === "turn" ? (level === undefined ? "–" : level + " %") : control.name]
    }

    Item {
        id: body
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: root.wide === root.device.w ? 0 : (root.device.w / 2 - root.device.core[0] - root.wide / 2) * root.unit
        width: root.device.w * root.unit; height: root.device.h * root.unit
        y: Math.max(0, (root.height - height) / 2)
        Loader { active: !!root.device.half; anchors.fill: parent; sourceComponent: PadBody { view: root } }
        RectangularShadow { visible: !root.device.half; anchors.fill: parent; radius: 16 * root.unit; blur: 40; offset.y: 14; color: Qt.rgba(0, 0, 0, 0.4) }
        Rectangle {
            visible: !root.device.half
            anchors.fill: parent
            radius: 16 * root.unit
            border.color: Qt.rgba(1, 1, 1, 0.07)
            gradient: Gradient { GradientStop { position: 0; color: root.bodyTop } GradientStop { position: 1; color: root.bodyFoot } }
        }
        Repeater {
            model: root.device.drawn
            delegate: DevicePart { view: root }
        }
        Repeater {
            model: root.device.controls
            delegate: DeviceControl {
                required property var modelData
                view: root; control: modelData
                onClicked: root.clicked(modelData.id)
            }
        }
        Repeater {
            model: root.beside ? root.device.controls : []
            delegate: DeviceLabel {
                required property var modelData
                view: root; control: modelData
                onClicked: root.clicked(modelData.id)
            }
        }
    }
}

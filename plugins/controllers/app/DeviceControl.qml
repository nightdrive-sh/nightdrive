import QtQuick
import qs

// One control on the drawing, drawn by its type: a knob or a wheel at its level, a pad in its light, a button with what is
// printed on it; its action's name on or under it, or only its icon where the drawing is too small for words. A click
// picks it. The device's own colours are its plastic's, not the theme's: DeviceView has them.
Item {
    id: root
    required property var view          // DeviceView: the unit, the plastic, the blink
    required property var control       // the device file's
    readonly property QtObject c: view.c
    readonly property real u: view.unit
    readonly property var entry: view.store.entry(view.device.id, control.id)
    readonly property bool has: !!entry && !view.away
    readonly property bool picked: view.picked === control.id
    readonly property bool round: ["knob", "round", "stick"].indexOf(control.type) >= 0
    readonly property bool pads: !!control.side       // a game controller's: its action's words are beside the body (DeviceLabel)
    readonly property var live: view.live.pads && view.live.pads[control.id] || null
    // Where it stands: its action's level, else where the device says it is
    readonly property real value: {
        const level = entry ? view.store.levels[entry.action] : undefined, place = (view.live.places || {})[control.id]
        return level !== undefined ? level : place !== undefined ? place : control.springs ? 50 : 0
    }
    signal clicked()
    x: control.x * u; y: control.y * u
    width: control.w * u; height: control.h * u
    opacity: view.away && control.type !== "pad" ? 0.75 : 1
    z: picked ? 1 : 0

    // Used on the device just now: a short press in the drawing too, so the hand finds it on the screen
    readonly property var touched: view.live.touched || [0, ""]
    property int seen: touched[0]
    onTouchedChanged: {
        const news = touched[0] !== seen
        seen = touched[0]
        if (news && touched[1] === control.id) hit.restart()
    }
    SequentialAnimation {
        id: hit
        NumberAnimation { target: face; property: "scale"; to: 0.93; duration: 60 }
        NumberAnimation { target: face; property: "scale"; to: 1; duration: 120 }
    }

    Loader {
        id: face
        anchors.fill: parent
        sourceComponent: ({ knob: knob, wheel: wheel, pad: pad, stick: stick })[root.control.type] || button
    }
    Component {
        id: knob
        DeviceKnob { view: root.view; value: root.value / 100; on: root.has }
    }
    Component {
        id: wheel
        Rectangle {
            radius: 6 * root.u
            color: root.view.hollow
            border.color: root.view.edge
            Rectangle {
                x: parent.width * 0.12; width: parent.width * 0.76; height: parent.height * 0.12
                y: parent.height * (0.84 - 0.8 * root.value / 100)
                radius: 4 * root.u
                gradient: Gradient { GradientStop { position: 0; color: root.view.capTop } GradientStop { position: 1; color: root.view.capFoot } }
            }
        }
    }
    Component {
        id: stick
        Rectangle {
            radius: width / 2
            color: root.view.hollow
            Rectangle {
                anchors.centerIn: parent
                width: parent.width * 0.74; height: width; radius: width / 2
                border.width: Math.max(1, 5 * root.u); border.color: root.view.cap
                gradient: Gradient { GradientStop { position: 0; color: root.view.buttonTop } GradientStop { position: 1; color: root.view.buttonFoot } }
            }
        }
    }
    Component {
        id: pad
        DevicePad { view: root.view; entry: root.has ? root.entry : null; live: root.live }
    }
    Component {
        id: button
        Rectangle {
            readonly property string stamp: root.control.print || ""
            readonly property bool glyph: /^[a-z][a-z0-9-]+$/.test(stamp)
            radius: root.round ? width / 2 : (root.control.type === "bumper" ? 12 : 6) * root.u
            topLeftRadius: root.control.type === "trigger" ? 26 * root.u : radius
            topRightRadius: topLeftRadius
            border.width: root.pads ? 1 : 0; border.color: root.view.track
            gradient: Gradient { GradientStop { position: 0; color: root.view.buttonTop } GradientStop { position: 1; color: root.view.buttonFoot } }
            Rectangle { visible: !root.round && root.control.type !== "trigger"; width: parent.width - 2 * parent.radius; x: parent.radius; height: 1; color: root.view.shine }
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                width: parent.width - 4
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                lineHeight: 1.1
                text: parent.glyph ? Icons.g(parent.stamp) : parent.stamp
                font.family: parent.glyph ? Icons.familyLight : root.c.font
                font.pixelSize: Math.max(1, (root.round ? root.control.w * (parent.glyph ? 0.52 : 0.44) : root.pads ? 14 : parent.glyph ? 16 : root.control.w < 50 ? 9.5 : 11) * root.u)
                font.weight: root.pads && !parent.glyph ? Theme.weight.demibold : Theme.weight.normal
                color: root.control.tint ? root.control.tint : root.control.id === "record" ? root.view.red : root.has ? root.view.bright : root.view.printed
            }
        }
    }

    // The picked one's frame
    Rectangle {
        visible: root.picked
        anchors.fill: parent
        anchors.margins: -3 - 2 * root.u
        radius: root.round ? width / 2 : 9 * root.u
        color: "transparent"
        border.width: 2
        border.color: root.view.hasKeys || !root.c.keyboard ? root.c.accent : root.c.dim
    }

    // The action under it. A pad has its own, and a tall button between the pads no room
    Text {
        textFormat: Text.PlainText
        visible: root.has && !root.pads && root.control.type !== "pad" && !(root.control.type === "button" && root.control.w < 50)
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height + (root.round ? 4 : 3) * root.u
        width: (root.round ? 74 : root.control.w + 6) * root.u
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        maximumLineCount: root.round && !root.view.small ? 2 : 1
        elide: Text.ElideRight
        lineHeight: 0.95
        text: !root.entry ? "" : root.view.small ? Icons.g(root.entry.icon) : root.entry.short
        font.family: root.view.small ? Icons.familyLight : root.c.font
        font.pixelSize: root.view.small ? Math.max(9, 15 * root.u) : Math.max(10, Math.min(Theme.size.body, 11.5 * root.u))
        color: root.picked || root.view.small ? root.c.accent : root.view.words
    }

    HoverHandler { cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
}

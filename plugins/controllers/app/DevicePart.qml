import QtQuick
import qs

// What is on the drawing and does nothing here (the device file's `drawn`): the display, a printed button of the device's
// own, the piano keys, a stick's hollow.
Item {
    id: root
    required property var view
    required property var modelData
    readonly property real u: view.unit
    x: modelData.x * u; y: modelData.y * u
    width: modelData.w * u; height: modelData.h * u
    Loader {
        anchors.fill: parent
        sourceComponent: ({ display: displayPart, print: printPart, keys: keysPart, well: wellPart })[root.modelData.type] || null
    }
    Component {
        id: displayPart
        Rectangle {
            radius: 5 * root.u
            color: "#0b0d14"
            border.color: "#333342"
            Column {
                anchors.verticalCenter: parent.verticalCenter
                x: 9 * root.u
                width: parent.width - 2 * x
                Repeater {
                    model: 2
                    Text {
                        required property int index
                        textFormat: Text.PlainText
                        width: parent.width
                        elide: Text.ElideRight
                        text: root.view.said[index]
                        font.family: root.view.c.mono; font.pixelSize: Math.max(1, 12 * root.u)
                        color: index ? "#8ea6d6" : "#cfe0ff"
                    }
                }
            }
        }
    }
    // The hollow a stick or the d-pad sits in
    Component {
        id: wellPart
        Rectangle { radius: width / 2; color: "#1f1f27" }
    }
    Component {
        id: printPart
        Rectangle {
            radius: 5 * root.u
            color: "#26262f"
            Text {
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: root.modelData.text
                font.family: root.view.c.font; font.pixelSize: Math.max(1, 10.5 * root.u)
                color: "#7d7889"
            }
        }
    }
    Component {
        id: keysPart
        Rectangle {
            readonly property real white: width / root.modelData.whites
            color: "#0c0c10"
            Repeater {
                model: root.modelData.whites
                Rectangle {
                    required property int index
                    x: index * parent.white + (index ? 1 : 0) * root.u
                    width: parent.white - (index ? 2 : 1) * root.u; height: parent.height
                    bottomLeftRadius: 5 * root.u; bottomRightRadius: bottomLeftRadius
                    gradient: Gradient {
                        GradientStop { position: 0; color: "#d9d6df" }
                        GradientStop { position: 0.85; color: "#efedf3" }
                        GradientStop { position: 1; color: "#c9c6d0" }
                    }
                }
            }
            Repeater {
                model: root.modelData.blacks
                Rectangle {
                    required property int modelData
                    x: (modelData + 1) * parent.white - width / 2
                    width: 30 * root.u; height: parent.height * 0.6
                    bottomLeftRadius: 4 * root.u; bottomRightRadius: bottomLeftRadius
                    gradient: Gradient { GradientStop { position: 0; color: "#2a2932" } GradientStop { position: 1; color: "#121217" } }
                }
            }
        }
    }
}

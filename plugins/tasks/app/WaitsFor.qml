import QtQuick
import qs
import qs.kit

// "Waiting for #4362, #4361" (#4369, lib/waits_for.py): a task finished as far as it goes whose check needs those done
// first, in Ready's place on its row, its page and inside its parent. Each number a chip that opens that task, as a
// #N in a message does (NumberChip's opens); the row it sits on doesn't open with it.
Row {
    id: waits
    required property var c
    property var numbers: []
    property real pixelSize: Theme.size.body
    signal open(int n)

    visible: numbers.length > 0
    spacing: 6
    Text {
        id: words
        anchors.verticalCenter: parent.verticalCenter
        text: "Waiting for"
        font.family: waits.c.font; font.pixelSize: waits.pixelSize; font.weight: Theme.weight.medium
        color: waits.c.primary
    }
    Repeater {
        model: waits.numbers
        NumberChip {
            required property var modelData
            anchors.verticalCenter: parent.verticalCenter
            c: waits.c
            number: modelData
            opens: true
            onOpen: waits.open(modelData)
        }
    }
}

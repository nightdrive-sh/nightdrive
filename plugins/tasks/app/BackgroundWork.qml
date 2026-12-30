import QtQuick
import qs
import "Status.js" as Status

// What a task's Claude runs in the background, a line each (#6345): "Agent  Review #6260 diff  4 min". A command goes by
// its description, or its script's first line (lib/background_work.py). The state's words only count them ("Waiting for
// an agent"), and what they are is what tells a server from a result to wait for.
Column {
    id: box
    required property var c
    property var works: []           // [{agent, text, at}]
    visible: works.length > 0
    spacing: 4

    property double now: Date.now()
    onVisibleChanged: if (visible) now = Date.now()
    Timer { interval: 10000; running: box.visible; repeat: true; onTriggered: box.now = Date.now() }

    Repeater {
        model: box.works
        Row {
            id: line
            required property var modelData
            width: box.width
            spacing: 10
            Text {
                id: what
                text: line.modelData.agent ? "Agent" : "Command"
                font.family: box.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
                color: box.c.dim
            }
            Text {
                width: Math.min(implicitWidth, line.width - what.width - age.width - 2 * line.spacing)
                text: line.modelData.text
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 1
                font.family: box.c.font; font.pixelSize: Theme.size.body
                color: box.c.dim
            }
            Text {
                id: age
                text: Status.duration(line.modelData.at, box.now)
                font.family: box.c.font; font.pixelSize: Theme.size.body
                color: box.c.faint
            }
        }
    }
}

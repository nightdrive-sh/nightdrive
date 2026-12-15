import QtQuick

// The bar numbers over the roll. A click puts the play position there; a drag marks a loop the transport plays round
// (shown in the roll too), and a click on the loop takes it away.
Item {
    id: ruler
    required property QtObject c
    property real ppb: 40
    property real beats: 32
    property int beatsPerBar: 4
    property real grid: 0.25
    property real viewX: 0
    property real loopStart: 0
    property real loopEnd: 0
    property real playBeat: 0
    signal seek(real beat)
    signal setLoop(real start, real end)
    clip: true

    readonly property real barW: beatsPerBar * ppb
    // Every bar numbered when they're wide enough, else every second or fourth
    readonly property int labelEvery: barW >= 28 ? 1 : barW >= 14 ? 2 : 4

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.2) }
    Rectangle {
        visible: ruler.loopEnd > ruler.loopStart
        x: ruler.loopStart * ruler.ppb - ruler.viewX
        width: (ruler.loopEnd - ruler.loopStart) * ruler.ppb
        height: 6
        anchors.bottom: parent.bottom
        radius: 3
        color: ruler.c.accent
        opacity: 0.7
    }
    Repeater {
        model: Math.ceil(ruler.beats / ruler.beatsPerBar)
        delegate: Item {
            required property int index
            x: index * ruler.barW - ruler.viewX
            width: ruler.barW
            height: ruler.height
            Rectangle { width: 1; height: parent.height; color: ruler.c.divider }
            Text {
                visible: index % ruler.labelEvery === 0
                x: 5; anchors.verticalCenter: parent.verticalCenter; anchors.verticalCenterOffset: -2
                text: index + 1
                font.family: ruler.c.font; font.pixelSize: 10
                color: ruler.c.dim
            }
        }
    }
    // The play position's marker
    Rectangle {
        x: ruler.playBeat * ruler.ppb - ruler.viewX - 4
        y: ruler.height - 8
        width: 8; height: 8; radius: 4
        color: ruler.c.accent
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: ruler.c.divider }

    MouseArea {
        anchors.fill: parent
        property real from: -1
        property bool dragged: false
        function beatAt(x) {
            const b = (x + ruler.viewX) / ruler.ppb
            return Math.max(0, Math.min(ruler.beats, Math.round(b / ruler.beatsPerBar * 4) * ruler.beatsPerBar / 4))
        }
        onPressed: m => { from = beatAt(m.x); dragged = false }
        onPositionChanged: m => {
            const b = beatAt(m.x)
            if (Math.abs(b - from) >= 1) { dragged = true; ruler.setLoop(Math.min(from, b), Math.max(from, b)) }
        }
        onReleased: m => {
            if (dragged) return
            const b = (m.x + ruler.viewX) / ruler.ppb
            if (ruler.loopEnd > ruler.loopStart && b >= ruler.loopStart && b <= ruler.loopEnd && m.y > ruler.height - 8)
                ruler.setLoop(0, 0)
            else
                ruler.seek(Math.floor(b / ruler.grid) * ruler.grid)
        }
    }
}

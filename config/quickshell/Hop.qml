import QtQuick

// The bottom bar's one movement that wants you (#3126): two quick hops, a knock rather than a wave, then a rest until
// `every` ms have gone; at once when `on` comes true. A session that asks (SessionChip.qml) and Ask Claude's unseen
// answer (SessionsAsk.qml) both do it, as the transform of their icon: transform: Hop { on: … }
Translate {
    id: hop
    property bool on: false
    property int every: 6000
    property int height: 3     // px up and back
    readonly property SequentialAnimation knock: SequentialAnimation {
        running: hop.on
        loops: Animation.Infinite
        NumberAnimation { target: hop; property: "y"; to: -hop.height; duration: 120; easing.type: Easing.OutQuad }
        NumberAnimation { target: hop; property: "y"; to: 0; duration: 140; easing.type: Easing.InQuad }
        NumberAnimation { target: hop; property: "y"; to: -hop.height; duration: 120; easing.type: Easing.OutQuad }
        NumberAnimation { target: hop; property: "y"; to: 0; duration: 220; easing.type: Easing.OutBounce }
        PauseAnimation { duration: Math.max(0, hop.every - 600) }
        onRunningChanged: if (!running) hop.y = 0
    }
}

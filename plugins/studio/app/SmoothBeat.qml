import QtQuick
import "smoothbeat.js" as Smooth

// The playhead's beat drawn at the screen's rate (#5324): `beat` as it comes (the engine's pos, ~30 a second, or the
// marker while stopped), `value` where to draw it, moved every frame while playing (smoothbeat.js says how). A frame
// drawn every refresh while playing is its cost, and only while `active` (the roll or lane in sight).
QtObject {
    id: sb
    property real beat: 0
    property bool playing: false
    property bool active: true
    property real value: beat

    property var state: Smooth.make()
    function now() { return Date.now() / 1000 }
    function heard() {
        Smooth.heard(state, beat, playing, now())
        if (!playing || !active) value = beat
    }
    onBeatChanged: heard()
    onPlayingChanged: heard()
    onActiveChanged: heard()

    property FrameAnimation frames: FrameAnimation {
        running: sb.playing && sb.active
        onTriggered: sb.value = Smooth.frame(sb.state, sb.now())
    }
}

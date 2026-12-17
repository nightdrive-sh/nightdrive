import QtQuick
import QtQuick.Layouts
import qs

// The two effects every track sends to, in the Mixer's Master column (#5339; they were in the song's settings): the
// reverb's Room and Tone, the delay's Time, Repeats and Tone, the same Knob as the tracks' (amounts, not positions,
// #5334). Each turn is a change of the song (Song.setSong through `edit`), so the song file stays their one source,
// with undo and the autosave, and the engine gets them with the project as before.
GridLayout {
    id: fx
    required property QtObject c
    property var project: null
    signal edit(var changes)
    signal started()
    signal finished()
    columns: 4; columnSpacing: -6; rowSpacing: 2

    // The delay's times, in beats: the note values the song's settings offered as chips
    readonly property var times: [0.25, 0.5, 0.75, 1, 1.5]
    readonly property var timeNames: ["1/16", "1/8", "1/8 dotted", "1/4", "1/4 dotted"]
    readonly property var timeShort: ["1/16", "1/8", "1/8·", "1/4", "1/4·"]   // inside the 34 px ring
    readonly property int timeIndex: {
        if (!project) return 2
        let best = 0
        for (let i = 1; i < times.length; i++)
            if (Math.abs(times[i] - project.delay.time) < Math.abs(times[best] - project.delay.time)) best = i
        return best
    }

    function setFx(which, k, v) {
        const o = JSON.parse(JSON.stringify(project[which]))
        if (o[k] === v) return
        o[k] = v
        const ch = {}
        ch[which] = o
        edit(ch)
    }

    component Heading: Text {
        Layout.alignment: Qt.AlignVCenter
        Layout.preferredWidth: 52
        font.family: fx.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: fx.c.title
    }
    component FxKnob: Knob {
        c: fx.c
        size: 34; topPad: 4
        fill: fx.c.dim
        onStarted: fx.started()
        onFinished: fx.finished()
    }

    Heading { text: "Reverb" }
    FxKnob {
        label: "Room"; reset: 0.6
        value: fx.project ? fx.project.reverb.size : 0
        onMoved: v => fx.setFx("reverb", "size", v)
    }
    FxKnob {
        label: "Tone"; reset: 0.5
        objectName: "knob:Reverb tone"
        value: fx.project ? fx.project.reverb.tone : 0
        onMoved: v => fx.setFx("reverb", "tone", v)
    }
    Item { Layout.fillWidth: true }

    Heading { text: "Delay" }
    FxKnob {
        // Five steps: the turn is kept as it goes (dial), so a slow drag or the wheel's small steps add up to the next
        // time instead of snapping back; a time changed elsewhere (undo) puts the dial on its step
        id: timeKnob
        property real dial: 0.5
        readonly property real step: 1 / (fx.times.length - 1)
        label: "Time"; reset: 0.5
        value: Math.round(dial / step) === fx.timeIndex ? dial : fx.timeIndex * step
        valueText: fx.timeShort[fx.timeIndex]
        tip: fx.timeNames[fx.timeIndex]
        onMoved: v => {
            dial = v
            fx.setFx("delay", "time", fx.times[Math.round(v / step)])
        }
    }
    FxKnob {
        label: "Repeats"; reset: 0.35
        value: fx.project ? fx.project.delay.feedback / 0.9 : 0
        onMoved: v => fx.setFx("delay", "feedback", v * 0.9)
    }
    FxKnob {
        label: "Tone"
        objectName: "knob:Delay tone"
        reset: 0.5
        value: fx.project ? fx.project.delay.tone : 0
        onMoved: v => fx.setFx("delay", "tone", v)
    }
}

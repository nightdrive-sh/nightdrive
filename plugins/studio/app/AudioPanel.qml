import QtQuick
import QtQuick.Layouts
import qs

// An audio track's Sound page (#5318): what it records from and whether it is armed. The sources are PipeWire's (the
// engine asks pactl): the system's default first, the microphones and interfaces, then the monitors (what an output
// plays). Mono takes one of the source's channels (an interface's input 1 or 2), stereo its first two. Arm opens the
// input, and its meter moves; r then records a take onto the track from the marker. Studio plays nothing of the input
// back while it records: through the engine one would hear oneself late, so the interface's or headphones' own
// monitoring is the way to hear it.
RowLayout {
    id: panel
    required property QtObject c
    required property QtObject engine
    required property QtObject takes
    property var track: null
    signal edit(var changes)
    objectName: "audioPanel"
    spacing: 22

    readonly property var input: track && track.input ? track.input : ({ node: "", stereo: false, channel: 1 })
    readonly property bool armed: track !== null && takes.armed === track.id
    readonly property bool open: armed && engine.armed === track.id
    // The default first, then the sources that aren't monitors, then the monitors
    readonly property var sources: {
        const all = engine.inputs || []
        const named = all.filter(s => !s.monitor).concat(all.filter(s => s.monitor))
        const def = all.find(s => s.node === engine.defaultInput)
        return [{ node: "", name: "Default input" + (def ? " (" + def.name + ")" : ""),
                  channels: def ? def.channels : 2, monitor: false }].concat(named)
    }
    readonly property int picked: Math.max(0, sources.findIndex(s => s.node === input.node))
    readonly property int channels: Math.max(1, Math.min(8, sources[picked] ? sources[picked].channels : 2))
    // The inputs' list gives way in a narrow window (#5350), and the controls wrap; its narrowest: a narrow list, and Arm
    // and a short meter
    readonly property int minWidth: 150 + spacing + 200
    function set(changes) { edit({ input: Object.assign({}, input, changes) }) }

    ColumnLayout {
        Layout.preferredWidth: panel.width >= 640 ? 300 : 150
        Layout.fillHeight: true
        spacing: 6
        Text {
            text: "Input"
            font.family: panel.c.font; font.pixelSize: Theme.size.small; color: panel.c.faint
        }
        PresetList {
            Layout.fillWidth: true; Layout.fillHeight: true
            c: panel.c
            label: "inputs"
            names: panel.sources.map(s => s.name + (s.monitor ? "  ·  monitor" : ""))
            current: panel.picked
            onPicked: i => panel.set({ node: panel.sources[i].node, channel: Math.min(panel.input.channel || 1, panel.sources[i].channels || 1) })
        }
    }

    ColumnLayout {
        id: controls
        Layout.alignment: Qt.AlignTop
        Layout.fillWidth: true
        spacing: 12
        // Mono and Stereo, then the channel: on a line of their own in a narrow window, where they don't fit beside them
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Chip { c: panel.c; text: "Mono"; on: !panel.input.stereo; onClicked: panel.set({ stereo: false }) }
            Chip { c: panel.c; text: "Stereo"; on: panel.input.stereo === true; onClicked: panel.set({ stereo: true }) }
            Item { width: 10; height: 1 }
            // The channel and its chips together, onto the next line as one
            Row {
                spacing: 6
                Text {
                    visible: !panel.input.stereo && panel.channels > 1
                    height: 26; verticalAlignment: Text.AlignVCenter
                    text: "Channel"
                    font.family: panel.c.font; font.pixelSize: Theme.size.small; color: panel.c.faint
                }
                Repeater {
                    model: !panel.input.stereo && panel.channels > 1 ? panel.channels : 0
                    delegate: Chip {
                        required property int index
                        c: panel.c
                        text: String(index + 1)
                        on: (panel.input.channel || 1) === index + 1
                        onClicked: panel.set({ channel: index + 1 })
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Chip {
                objectName: "arm"
                c: panel.c
                large: true
                text: panel.armed ? "●  Armed" : "Arm"
                on: panel.armed
                onClicked: if (panel.track) panel.takes.toggle(panel.track.id)
            }
            MixMeter {
                Layout.fillWidth: true
                Layout.minimumWidth: 60
                Layout.maximumWidth: 220
                Layout.preferredHeight: 6
                c: panel.c
                peak: panel.open ? panel.engine.inputPeak : 0
                opacity: panel.open ? 1 : 0.4
            }
        }
    }
}

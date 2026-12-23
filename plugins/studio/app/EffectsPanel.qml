import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "effects.js" as Effects

// The picked track's own effects (#5299), the bottom panel's Effects page (Studio.qml): the chain at the left
// (EffectChain.qml: pick one, switch it on or off, + Effect), the picked effect's presets beside it (PresetList.qml,
// as the synth's), and its knobs (Knob.qml, one size) under its name, with switching it on or off and taking it away.
// It moves in the chain by a drag in the list (#5349); a right click there opens its menu (EffectMenu.qml, #5363). A preset sets every knob, which can then be turned; a knob's units show over it as it is turned.
// "+ Effect" lists the effects, and under Chains a few that go together, which take the place of the track's. The
// master's chain (#5382) is edited here the same way, the song's own effects over the whole mix.
Item {
    id: panel
    required property QtObject c
    required property QtObject song
    property var track: null
    // A note-effect group's chain (#5367) rather than the track's: `track` is then the group, as { id, effects }, and
    // Song's effect functions edit it (Song.noteFx)
    property bool notes: false
    // The master's chain (#5382): `track` is then { id: -1, effects } and the edits go to Song's track `master`
    property bool master: false
    // Which of Song's tracks the edits go to
    readonly property int target: master ? song.master : song.picked
    property int current: 0
    property var touched: ({})             // the knobs a touched hardware knob turns (Recorder.qml, #5424)
    property var ghosts: ({})              // where a MIDI keyboard's uncaught knobs are, by knob (Recorder.qml, #5321)
    objectName: "effectsPanel"
    clip: true

    readonly property var effects: track && track.effects ? track.effects : []
    readonly property int picked: effects.length ? Math.max(0, Math.min(current, effects.length - 1)) : -1
    readonly property var fx: picked >= 0 ? effects[picked] : null
    readonly property var def: fx ? Effects.byType(fx.type) : null
    // In a narrow window the lists give way (#5350), then the knobs wrap into a column that scrolls; its narrowest:
    // both lists' and room for the effect's name, On and its bin
    readonly property bool narrow: width < 620
    readonly property int minWidth: 120 + 25 + 100 + 12 + 146

    // Another track: its first effect
    readonly property int trackId: track ? track.id : -1
    onTrackIdChanged: { current = 0; rowMenu.close() }
    // The Sound page shown (a click on its tab, `e`): the menus don't stay open over it
    onVisibleChanged: if (!visible) { if (menu.shown) menu.close(); rowMenu.close() }

    function add(type, preset) {
        const j = song.addEffect(target, type, preset)
        if (j >= 0) current = j
    }
    function chain(name) { song.setChain(target, name); current = 0 }
    // The picked one (its bin), or effect j (the list's menu): the picked stays on the same effect where it can
    function remove(j) {
        if (j === undefined) j = picked
        const was = picked
        song.removeEffect(target, j)
        current = was > j ? was - 1 : was === j ? Math.max(0, j - 1) : was
    }
    // The effect at `from` dragged to index `to`: it is the one picked after, where it landed
    function move(from, to) { current = song.moveEffect(target, from, to) }
    // The effect before or after (a Launchkey's Shift + Track ◀ ▶), stopping at the ends
    function step(d) { if (effects.length) current = Math.max(0, Math.min(effects.length - 1, picked + d)) }

    // The menu: the effects, then Chains › (a level of its own, AppMenu's opens)
    readonly property var glyphs: ({ eq: "sliders-horizontal", compressor: "gauge", drive: "flame", chorus: "waves",
        phaser: "orbit", flanger: "wind", filter: "filter", bitcrusher: "grid-3x3", delay: "repeat", reverb: "church" })
    function menuRows() {
        const rows = Effects.LIST.map(d => ({ id: d.type, text: d.name, glyph: glyphs[d.type] }))
        rows.push({ id: "chains", text: "Chains", glyph: "layers", opens: true, line: true })
        return rows
    }
    function menuPicked(item) {
        if (item.id === "chains") {
            menu.backable = true
            menu.title = "Chains"
            menu.hint = panel.notes ? "In place of these notes' effects" : panel.master ? "In place of the master's effects"
                      : "In place of this track's effects"
            menu.menuWidth = 380
            menu.turn(Effects.CHAINS.map(ch => ({ id: "chain:" + ch.name, text: ch.name, glyph: "layers",
                detail: ch.effects.map(e => Effects.byType(e.type).name).join(" · ") })))
        } else if (item.id.indexOf("chain:") === 0) chain(item.id.slice(6))
        else add(item.id)
    }
    function effectsLevel() { menu.backable = false; menu.title = ""; menu.hint = ""; menu.menuWidth = 260 }
    function openMenu(from) { effectsLevel(); menu.open(from, menuRows()) }
    function openMenuAt(item, pos) { effectsLevel(); menu.openAt(item, pos, menuRows()) }
    function openAdd() { openMenu(chainList.addButton) }
    // A right click on the list: an effect's own menu, or on its empty room this one at the pointer (EffectMenu.qml)
    EffectMenu { id: rowMenu; c: panel.c; song: panel.song; panel: panel }
    AppMenu {
        id: menu
        objectName: "addEffectMenu"
        c: panel.c
        search: false
        menuWidth: 260
        maxRows: 12
        onPicked: item => panel.menuPicked(item)
        onWentBack: { panel.effectsLevel(); menu.turn(panel.menuRows()) }
    }

    RowLayout {
        anchors.fill: parent
        spacing: panel.narrow ? 12 : 16

        EffectChain {
            id: chainList
            Layout.preferredWidth: panel.narrow ? 120 : 160
            Layout.fillHeight: true
            c: panel.c
            effects: panel.effects
            current: panel.picked
            onPicked: j => panel.current = j
            onToggled: j => panel.song.setEffectOn(panel.target, j, !panel.effects[j].on)
            onAddAsked: from => panel.openMenu(from)
            onMenuAsked: (j, item, pos) => { if (j >= 0) panel.current = j; rowMenu.openAt(item, pos, j) }
            onMoved: (from, to) => panel.move(from, to)
        }
        Rectangle { Layout.fillHeight: true; width: 1; color: panel.c.divider }

        // No effects yet: what they are, in a line or two
        Text {
            visible: panel.fx === null
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 6
            wrapMode: Text.Wrap
            text: panel.master
                  ? "No effects on the master yet. + Effect adds one, or a chain of a few that go together: the whole mix goes through them in order, after every track's own and its volume and pan, before the limiter. A Compressor or an EQ to finish the song, a Reverb to put it all in one room."
                  : panel.notes
                  ? "No effects on these notes yet. + Effect adds one, or a chain of a few that go together: only these notes go through them, before the track's own effects, and a Delay's or Reverb's tail rings on past them."
                  : "No effects on this track yet. + Effect adds one: EQ, Compressor, Drive, Chorus, Phaser, Flanger, Filter, Bitcrusher, its own Delay or Reverb, or a chain of a few that go together. The sound goes through them in order, before the mix."
            font.family: panel.c.font; font.pixelSize: Theme.size.body; color: panel.c.dim
        }

        PresetList {
            visible: panel.def !== null
            Layout.preferredWidth: panel.narrow ? 100 : 150
            Layout.fillHeight: true
            label: "effect"
            c: panel.c
            names: panel.def ? panel.def.presets.map(p => p.name) : []
            current: panel.fx ? Effects.presetIndex(panel.fx) : -1
            near: panel.fx && Effects.presetIndex(panel.fx) < 0 ? Effects.nearestPreset(panel.fx) : -1
            onPicked: i => panel.song.setEffectPreset(panel.target, panel.picked, panel.def.presets[i].name)
        }

        ColumnLayout {
            visible: panel.fx !== null
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 4

            RowLayout {
                id: header
                Layout.fillWidth: true
                spacing: 6
                Text {
                    // Its whole name up to 220 px, less in a narrow window: On and the bin stay whole beside it
                    Layout.preferredWidth: Math.max(30, Math.min(implicitWidth, 220, header.width - 8 - 52 - 30 - 12))
                    Layout.rightMargin: 8
                    elide: Text.ElideRight
                    text: panel.def ? panel.def.name : panel.fx ? panel.fx.type + " (from a newer Studio)" : ""
                    font.family: panel.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
                    color: panel.fx && panel.fx.on ? panel.c.title : panel.c.faint
                }
                Chip {
                    objectName: "effectOn"
                    c: panel.c
                    text: panel.fx && panel.fx.on ? "On" : "Off"
                    width: 52
                    on: panel.fx ? panel.fx.on : false
                    onClicked: panel.song.setEffectOn(panel.target, panel.picked, !panel.fx.on)
                }
                AppIconButton {
                    objectName: "removeEffect"
                    c: panel.c; glyph: "trash-2"; tip: "Remove this effect"
                    onClicked: panel.remove()
                }
                Item { Layout.fillWidth: true }
            }

            // Its knobs, one size, as the sound's (#5311); the value in units over the one turned. In a narrow window
            // they wrap, and past the panel's height scroll
            VScroll {
                id: knobBox
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: panel.c
                Flow {
                    id: fxKnobs
                    width: knobBox.contentWidth
                    spacing: 6
                    // As many whole knobs a row as fit, 86 px each while they do, else sharing the row
                    readonly property int count: panel.def ? panel.def.knobs.length : 1
                    readonly property int perRow: Math.max(1, Math.min(count, Math.floor((width + spacing) / (66 + spacing))))
                    readonly property real knobWidth: Math.floor(Math.min(86, (width - spacing * (perRow - 1)) / perRow))
                    opacity: panel.fx && panel.fx.on ? 1 : 0.5
                    Repeater {
                        model: panel.def ? panel.def.knobs : []
                        delegate: Knob {
                            required property var modelData
                            readonly property real defaultValue: panel.def.presets[0].params[modelData.k]
                            readonly property real raw: panel.fx && panel.fx.params[modelData.k] !== undefined
                                                        ? panel.fx.params[modelData.k] : defaultValue
                            width: fxKnobs.knobWidth
                            wheel: !knobBox.canScroll
                            c: panel.c
                            label: modelData.label
                            reset: defaultValue
                            value: raw
                            ghost: panel.ghosts[modelData.k] !== undefined ? panel.ghosts[modelData.k] : -1
                            touched: panel.touched[modelData.k] === true
                            tip: Effects.show(panel.fx.type, modelData.k, raw)
                            onStarted: panel.song.beginGesture()
                            onFinished: panel.song.endGesture()
                            onMoved: v => panel.song.setEffectParam(panel.target, panel.picked, modelData.k, v)
                        }
                    }
                }
            }
        }
    }
}

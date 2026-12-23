import QtQuick

// List of audio devices (SoundState.qml reads them): kind "sink" = outputs (default), "source" = microphones. The
// selected device gets a check mark, a click changes the default device.
// Used in the Sound and Music menus, and in Deck's window. The Sound menu gives its two lists its own `sound`; without
// one the list reads for itself, every second while `active` is true.
// Outputs also list paired Bluetooth headphones that aren't connected: a click connects them and makes them the output
// (no need to go through the Bluetooth menu). Whether they're in range isn't known without a scan, so a failed connect shows an error.
// Microphones also list connected headphones in music mode, which have no microphone then: a click switches them to
// headset mode and makes theirs the default, and picking another microphone switches them back (hypr/scripts/bt-mic).
Column {
    id: o
    width: parent ? parent.width : 300
    spacing: 2

    property bool active: true
    property string kind: "sink"      // "sink" | "source"
    readonly property bool mic: kind === "source"
    property SoundState sound: null
    readonly property SoundState snd: sound || own.item && own.item.reader
    Loader {
        id: own
        active: o.sound === null
        sourceComponent: Item {
            readonly property SoundState reader: SoundState { active: o.active; pairable: !o.mic; mics: o.mic }
            Component.onCompleted: reader.refresh()   // also while not active: the list is there as it is first shown
        }
    }

    // One list in SoundState's order (rank), the headphones a click connects or switches to headset mode among them
    function group(d) { return d.type === "btconnect" ? 3 : d.type === "btmic" ? 2 : o.snd.rank(d) }
    readonly property var rows: {
        if (!o.snd) return []
        const devices = o.mic ? o.snd.sources : o.snd.sinks
        // A paired device whose output is already here is connected, whatever a stale btList says: matched by address
        const live = devices.map(d => d.mac).filter(m => m !== "")
        const r = devices.map(d => Object.assign({ type: "dev" }, d))
            .concat((o.mic ? o.snd.btMics : []).map(d => Object.assign({ type: "btmic" }, d)))
            .concat((o.mic ? [] : o.snd.btList.filter(d => live.indexOf(d.mac.toUpperCase()) < 0)).map(d => Object.assign({ type: "btconnect" }, d)))
        return r.sort((a, b) => o.group(a) - o.group(b) || a.name.localeCompare(b.name))
    }

    Repeater {
        model: o.rows
        delegate: Loader {
            required property var modelData
            width: o.width
            sourceComponent: modelData.type === "btmic" ? btMicRow : modelData.type === "btconnect" ? btConnectRow : devRow
            readonly property var d: modelData
        }
    }
    Component {
        id: devRow
        MenuRow {
            readonly property var modelData: parent.d
            width: o.width
            active: modelData.current
            checkIcon: modelData.current ? "check" : ""
            label: modelData.name
            danger: o.snd.refused.includes(modelData.node)
            detail: danger ? "no audio (Apple bug)" : o.mic && modelData.bt ? "headset mode" : ""
            icon: o.snd.icon(modelData, o.mic)
            onClicked: o.snd.pick(modelData, o.mic)
        }
    }
    Component {
        id: btMicRow
        MenuRow {
            readonly property var modelData: parent.d
            width: o.width
            icon: "headphones"
            label: modelData.name
            busy: o.snd.btMicBusy === modelData.card
            danger: o.snd.btMicFailed === modelData.card
            detail: danger ? "didn't switch" : "headset mode"
            onClicked: o.snd.useBtMic(modelData.card)
        }
    }
    Component {
        id: btConnectRow
        MenuRow {
            readonly property var modelData: parent.d
            width: o.width
            icon: "headphones"
            label: modelData.name
            busy: o.snd.btBusy === modelData.mac
            danger: o.snd.btFailed === modelData.mac
            detail: danger ? "not found" : "connect"
            onClicked: o.snd.btConnect(modelData)
        }
    }
}

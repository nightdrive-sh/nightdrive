import QtQuick
import qs
import qs.kit

// A print's infill, supports, way up, size and mirror on its page (#5403, #5493, #5494), under its material and copies: each Forge's own until
// chosen here or by accepting what Claude proposed (lib/choices.py). Draft.qml keeps them and slices with them. A plate
// of several models has none: each model on it keeps its own.
Column {
    id: root
    required property QtObject c
    required property var draft
    spacing: 10
    readonly property var item: draft.item
    component Head: Text {
        font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
        color: root.c.dim
    }

    // The infill Forge's own comes to: the designer's or the profile's, as the last answer said
    readonly property int own: item && item.infill === null ? item.infill_now : 15
    readonly property var fills: {
        const out = [{ id: "auto", name: "Forge's own (" + own + " %)" }]
        const steps = [10, 15, 20, 25, 30, 40, 50, 75, 100]
        if (draft.infill !== null && steps.indexOf(draft.infill) < 0) steps.push(draft.infill)
        for (const n of steps.sort((a, b) => a - b)) out.push({ id: String(n), name: n + " %" })
        return out
    }
    Head { text: "Infill" }
    AppSelect {
        id: fill
        width: Math.min(root.width, 240)
        c: root.c
        options: root.fills
        picked: root.draft.infill === null ? "auto" : String(root.draft.infill)
        onPickedChanged: root.draft.setInfill(picked === "auto" ? null : Number(picked))
        Connections { target: root.draft; function onInfillChanged() { fill.picked = root.draft.infill === null ? "auto" : String(root.draft.infill) } }
    }

    Item { width: 1; height: 4 }
    Head { text: "Supports" }
    Row {
        spacing: 12
        AppSegments {
            c: root.c
            readonly property var ids: ["auto", "on", "off"]
            options: [{ label: "Auto" }, { label: "On" }, { label: "Off" }]
            current: ids.indexOf(root.draft.supports)
            onPicked: i => root.draft.setSupports(ids[i])
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.draft.supports === "auto" && root.item !== null && root.draft.fresh
            text: root.item && root.item.supports_now ? "on: parts hang in the air" : "none needed"
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
        }
    }

    Item { width: 1; height: 4 }
    Head { text: "Way up" }
    AppSelect {
        id: way
        width: Math.min(root.width, 240)
        c: root.c
        options: [{ id: "auto", name: "Forge's own" }, { id: "bottom", name: "As its file has it" }, { id: "top", name: "Upside down" },
                  { id: "front", name: "On its front" }, { id: "back", name: "On its back" },
                  { id: "left", name: "On its left side" }, { id: "right", name: "On its right side" }]
        picked: root.draft.down
        onPickedChanged: root.draft.setDown(picked)
        Connections { target: root.draft; function onDownChanged() { way.picked = root.draft.down } }
    }

    // Its size as a percentage of its file's: a few steps here, any other from Claude or `nightforge set PRINT scale N`
    // (shown among them). The measures are those of the latest slice, of the size on show once it has come
    readonly property var scales: {
        const out = [{ id: "auto", name: "As its file has it (100 %)" }]
        const steps = [25, 50, 75, 90, 110, 125, 150, 200]
        if (draft.scalePercent !== null && steps.indexOf(draft.scalePercent) < 0) steps.push(draft.scalePercent)
        for (const n of steps.sort((a, b) => a - b)) out.push({ id: String(n), name: n + " %" })
        return out
    }
    Item { width: 1; height: 4 }
    Head { text: "Size" }
    AppSelect {
        id: size
        width: Math.min(root.width, 240)
        c: root.c
        options: root.scales
        picked: root.draft.scalePercent === null ? "auto" : String(root.draft.scalePercent)
        onPickedChanged: root.draft.setScale(picked === "auto" ? null : Number(picked))
        Connections { target: root.draft; function onScalePercentChanged() { size.picked = root.draft.scalePercent === null ? "auto" : String(root.draft.scalePercent) } }
    }
    // Under it, not beside: the measures are longer than the room a narrow page leaves there
    Text {
        visible: root.item !== null && !!root.item.size && root.draft.fresh
        text: visible ? root.item.size.map(x => Math.round(x * 10) / 10).join(" × ") + " mm on the bed" : ""
        font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
    }

    // Mirrored across one of the file's axes, its way up kept: a left-hand version of a right-hand model (#5494)
    Item { width: 1; height: 4 }
    Head { text: "Mirror" }
    AppSegments {
        c: root.c
        readonly property var ids: ["off", "x", "y"]
        options: [{ label: "Off" }, { label: "Left to right" }, { label: "Front to back" }]
        current: ids.indexOf(root.draft.mirror)
        onPicked: i => root.draft.setMirror(ids[i])
    }
}

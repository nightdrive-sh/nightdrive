import QtQuick
import qs
import qs.kit

// A print's infill, supports and way up on its page (#5403), under its material and copies: each Forge's own until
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
}

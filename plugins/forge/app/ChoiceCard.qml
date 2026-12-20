import QtQuick
import qs
import qs.kit

// What Claude beside the models proposes (#5403), in the kit's ClaudeOfferCards: each model with what changes, its value
// now and after, as lib/model_offer.py read it from the library (not as Claude tells it), Claude's why under it, and the
// plate they go on together. One press takes it all to the model's page (or adds the files with it); Print is still
// the user's, there. No rows of their own for the keys: ⏎ presses the button the keys are on.
Rectangle {
    id: root
    required property QtObject c
    required property var store
    property var offer: ({ items: [] })     // { id, kind, items: [{ n, name, new, was, to, settings, why }], together, group: { name, joins },
                                            // defaults: { material, name, lines, why } (#5491);
                                            // a split's: items [{ name, copies, pieces, size_mm }], source { name }, why;
                                            // a cut's (#5496): items [{ name, side, material, size_mm, fits, copies }],
                                            // source { name }, picture (the halves drawn apart), axis, at, why;
                                            // a join's (#5495): items [{ name, copies }], name, back, in_place, material, in_group, why;
                                            // a material's (#5527): action (new, rename, delete), name, was, from_name,
                                            // lines (a new one's values against those it is made from), prints, why
    property bool busy: false
    property int keyRow: -2                 // -1: the keys on its buttons (ClaudeOfferCards), -2 elsewhere
    property int keyAt: 0
    readonly property var rows: []
    signal accept(var items)
    signal drop(var which)
    function press() { buttons.press() }
    function dropKey() { drop("all") }

    readonly property bool files: offer.kind === "files" && offer.items.length > 0    // a material's alone adds nothing
    readonly property bool split: offer.kind === "split"        // a model into prints of its own (#5490, model_split.py)
    readonly property bool joins: offer.kind === "join"         // prints into one (#5495, model_join.py)
    readonly property bool cuts: offer.kind === "cut"           // a model in two by a plane (#5496, model_cut.py)
    readonly property bool parts: split || cuts                 // the whole into prints of its own, it to the trash
    readonly property bool makes: offer.kind === "models" && offer.items.some(i => !!i.new)   // a new print (#5494)
    readonly property bool own: offer.kind === "material"       // a material of the user's own (#5527, material_offer.py)
    readonly property string ownTitle: !own ? "" : offer.action === "new" ? "New material, from " + offer.from_name
        : offer.action === "rename" ? "Rename a material" : "Delete a material"
    readonly property string ownButton: !own ? "" : offer.action === "new" ? "Make " + offer.name
        : offer.action === "rename" ? "Rename" : "Delete " + offer.name
    readonly property var sides: ({ auto: "Forge's own", bottom: "As its file has it", top: "Upside down", front: "On its front",
                                    back: "On its back", left: "On its left side", right: "On its right side" })
    function material(id) { const m = store.materials.find(x => x.id === id); return m ? m.name : String(id).toUpperCase() }
    // A value as the page says it; was: the one now, with what Forge's own comes to
    function said(field, v, was) {
        if (field === "material") return material(v)
        if (field === "copies") return String(v)
        if (field === "infill") return v === null ? "Forge's own" + (was ? " (" + was.infill_now + " %)" : "") : v + " %"
        if (field === "supports") return v === "auto" || v === null ? "Auto" + (was ? (was.supports_now ? " (on)" : " (off)") : "") : v === "on" ? "On" : "Off"
        if (field === "mirror") return v === "x" ? "Left to right" : v === "y" ? "Front to back" : "Off"
        return sides[v === null || v === undefined ? "auto" : v] || v
    }
    component Setting: Text {
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
    }
    readonly property var names: ({ material: "Material", infill: "Infill", supports: "Supports", down: "Way up", scale: "Size",
                                    mirror: "Mirror", copies: "Copies" })
    // A size (#5493) as the backend read it: its percentage of the file's and the measures it comes to, now and after
    function lines(i) {
        if (!i.to) return []
        return ["material", "infill", "supports", "down", "scale", "mirror", "copies"].filter(f => f in i.to)
            .map(f => ({ name: names[f], text: f === "scale" && i.sizes ? i.sizes.was + "  →  " + i.sizes.now
                : (root.files && !i.existing ? "" : said(f, i.was[f], i.was) + "  →  ") + said(f, i.to[f], null) }))
    }

    implicitHeight: col.implicitHeight + 26
    radius: 12
    color: c.solid
    border.width: 1
    border.color: c.divider
    Column {
        id: col
        x: 14; y: 13
        width: parent.width - 28
        spacing: 6
        Text {
            width: parent.width
            text: root.own ? root.ownTitle : root.split ? "Split " + root.offer.source.name + " into prints of its own"
                : root.cuts ? "Cut " + root.offer.source.name + " in two"
                : root.joins ? "Join into one print"
                : root.files ? "Add to the library" : root.makes ? "Make a new print" : root.offer.together ? "Change and lay on one plate"
                : root.offer.items.length || !root.offer.defaults ? "Change before printing" : "Change " + root.offer.defaults.name + " for every print"
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.demibold
            color: root.c.dim
        }
        // Where the cut goes, on the model: its halves drawn apart, the first grey and the other warm (cut.py)
        Image {
            visible: root.cuts && status === Image.Ready
            width: Math.min(parent.width, 220); height: visible ? width : 0
            anchors.horizontalCenter: parent.horizontalCenter
            source: root.cuts && root.offer.picture ? "file://" + root.offer.picture : ""
            fillMode: Image.PreserveAspectFit; smooth: true; asynchronous: true; cache: false
        }
        Repeater {
            model: root.offer.items
            Column {
                id: item
                required property var modelData
                width: col.width
                spacing: 3
                Text {
                    width: parent.width
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (item.modelData.new || item.modelData.name) + ((root.parts || root.joins) && item.modelData.copies > 1 ? "  ×" + item.modelData.copies : "")
                    font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                    color: root.c.title
                }
                Repeater {
                    model: root.lines(item.modelData)
                    Row {
                        required property var modelData
                        spacing: 10
                        Text {
                            width: 74
                            text: modelData.name
                            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                        }
                        Text {
                            width: item.width - 84
                            elide: Text.ElideRight; textFormat: Text.PlainText
                            text: modelData.text
                            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
                        }
                    }
                }
                // Its other settings (#5491), each this print's own: a material's for the material it will have
                Repeater {
                    model: item.modelData.settings || []
                    Setting {
                        required property var modelData
                        width: item.width
                        text: modelData.label + (modelData.material ? " (" + root.material(modelData.material) + ", this print only)" : "")
                              + ":  " + modelData.was + "  →  " + modelData.now
                    }
                }
                // A split's part: its size, or how many pieces it keeps together as the file lays them
                Text {
                    visible: root.split
                    width: parent.width
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: !root.split ? "" : item.modelData.size_mm ? item.modelData.size_mm.map(n => Math.round(n)).join(" × ") + " mm"
                        : item.modelData.pieces + " pieces as the model lays them"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                }
                // A cut's half: which side, its material and size as it lies, and whether Forge has to make it smaller
                Text {
                    visible: root.cuts
                    width: parent.width
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    readonly property var sides: ({ left: "Left", right: "Right", front: "Front", back: "Back", bottom: "Bottom", top: "Top" })
                    text: !root.cuts ? "" : (sides[item.modelData.side] || "") + " · " + root.material(item.modelData.material)
                          + " · " + item.modelData.size_mm.map(n => Math.round(n)).join(" × ") + " mm"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                }
                Text {
                    visible: root.cuts && !item.modelData.fits
                    width: parent.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: "Too big for the bed: Forge makes it smaller"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.warning
                }
                // A new print of the same file (#5494): the one talked about stays as it is
                Text {
                    visible: !!item.modelData.new
                    width: parent.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: "A new print of " + item.modelData.name + ", which stays as it is"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                }
                Text {
                    visible: !!item.modelData.existing
                    width: parent.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: "In the library already, as " + (item.modelData.existing || "") + ": this changes it"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.warning
                }
                // A print in another group leaves it (#5456): said, as that group loses a part
                Text {
                    readonly property string from: (item.modelData.was || {}).group || ""
                    visible: !!root.offer.group && from !== "" && from.toLowerCase() !== root.offer.group.name.toLowerCase()
                    width: parent.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: "Out of the group " + from
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.warning
                }
                Text {
                    visible: root.files && !item.modelData.existing && root.lines(item.modelData).length === 0
                    text: "As Forge makes it"
                    font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
                }
                Text {
                    visible: text !== ""
                    width: parent.width
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: item.modelData.why || ""
                    font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
                }
            }
        }
        Text {
            visible: !!root.offer.together
            width: parent.width
            wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: root.offer.together ? "Together on one plate, in " + root.material(root.offer.together.material)
                                        + (root.offer.together.why ? ": " + root.offer.together.why : "") : ""
            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
        }
        // A join: what it makes, and whether a split's parts go back where the whole had them
        Text {
            visible: root.joins
            width: parent.width
            wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: !root.joins ? "" : "As " + root.offer.name + (root.offer.back ? ", put back as it was before the split" : root.offer.in_place ? ", where the split had them" : ", side by side")
                  + ", in " + root.material(root.offer.material) + (root.offer.in_group ? ", in the group " + root.offer.in_group : "")
            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
        }
        Text {
            visible: (root.parts || root.joins) && !!root.offer.why
            width: parent.width
            wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: root.offer.why || ""
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.normal; color: root.c.dim
        }
        // A material of the user's own (#5527): its name, and a new one's values against those it is made from, each
        // as material_offer.py read it, so a range's value Claude picked is seen before it is kept
        Column {
            visible: root.own
            width: parent.width
            spacing: 3
            Text {
                width: parent.width
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: !root.own ? "" : root.offer.action === "rename" ? root.offer.was + "  →  " + root.offer.name : root.offer.name
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            Repeater {
                model: root.own ? root.offer.lines || [] : []
                Setting {
                    required property var modelData
                    width: parent.width
                    text: modelData.label + ":  " + modelData.was + "  →  " + modelData.now
                }
            }
            Setting {
                visible: root.own && root.offer.action === "new" && !(root.offer.lines || []).length
                width: parent.width
                text: "The same values as " + (root.offer.from_name || "")
                color: root.c.dim
            }
            Setting {
                visible: root.own && root.offer.action === "delete"
                width: parent.width
                text: !root.own ? "" : root.offer.prints ? (root.offer.prints === 1 ? "1 print goes" : root.offer.prints + " prints go")
                      + " back to " + root.offer.from_name : "No print is in it"
                color: root.offer.prints ? root.c.warning : root.c.dim
            }
            Text {
                visible: text !== ""
                width: parent.width
                wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: root.own ? root.offer.why || "" : ""
                font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
            }
        }
        // A material's values for every print in it, as its editor sets them (#5491)
        Column {
            visible: !!root.offer.defaults
            width: parent.width
            spacing: 3
            Text {
                visible: root.offer.items.length > 0
                width: parent.width
                text: root.offer.defaults ? root.offer.defaults.name + ", for every print" : ""
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: root.c.title
            }
            Repeater {
                model: root.offer.defaults ? root.offer.defaults.lines : []
                Setting {
                    required property var modelData
                    width: parent.width
                    text: modelData.label + ":  " + modelData.was + "  →  " + modelData.now
                }
            }
            Text {
                visible: text !== ""
                width: parent.width
                wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: root.offer.defaults ? root.offer.defaults.why : ""
                font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.dim
            }
        }
        // The whole they are parts of (#5456): one row in the library once accepted
        Text {
            visible: !!root.offer.group
            width: parent.width
            wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: root.offer.group ? (root.offer.group.joins ? "Into the group " : "As one group, ") + root.offer.group.name : ""
            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text
        }
        // The whole goes as the trash takes a print: said, with how it comes back
        Text {
            visible: root.parts || root.joins
            width: parent.width
            wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: root.parts ? root.offer.source.name + " goes to the trash: Undo brings it back"
                : root.joins ? "They go to the trash: Undo brings them back" : ""
            font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.dim
        }
        Item { width: 1; height: 4 }
        ClaudeOfferButtons {
            id: buttons
            c: root.c
            width: parent.width
            glyph: root.own ? (root.offer.action === "delete" ? "trash-2" : root.offer.action === "new" ? "plus" : "pencil")
                : root.parts ? "scissors" : root.joins ? "combine" : root.files || root.makes ? "plus" : root.offer.together ? "layout-grid" : "check"
            label: root.own ? root.ownButton : root.split ? "Split" : root.cuts ? "Cut" : root.joins ? "Join" : root.files ? "Add to the library" : root.makes ? "Make it" : root.offer.together ? "Make the plate"
                : root.offer.items.length || !root.offer.defaults ? "Take to the page" : "Change " + root.offer.defaults.name
            dismissLabel: "Not now"
            busy: root.busy
            keyAt: root.keyRow === -1 ? root.keyAt : -1
            onAccept: root.accept(root.offer.items)
            onDismiss: root.drop("all")
        }
    }
}

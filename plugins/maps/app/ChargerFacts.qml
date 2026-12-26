import QtQuick
import qs
import qs.kit
import "Charge.js" as Charge
import "MapMath.js" as M

// A charging point's part of the card (lib/chargers.py's card): by operator its plugs, how many of each are free and how old
// that is, what it costs and when it is open. What the operators don't tell is said to be unknown, never guessed.
Column {
    id: root
    required property QtObject c
    required property QtObject chargers
    readonly property var card: chargers.card
    property real now: Date.now() / 1000
    onCardChanged: now = Date.now() / 1000      // read again each minute, and the ages with it
    spacing: 12

    component Words: Text {
        width: parent ? parent.width : 0
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
    }
    // { price, more, plan }, or null
    function cost(w) { return w ? [w.price].concat(w.more).join(" · ") + (w.plan ? " · regular price" : "") : "Price unknown" }
    function free(n) { return n.free ? n.free + " of " + n.total + " free" : n.unknown ? "Availability unknown" : n.broken === n.total ? "Out of order" : n.total > 1 ? "All taken now" : "Taken now" }
    function tint(n) { return n.free ? c.ok : n.unknown ? c.dim : n.taken ? Charge.TAKEN : c.danger }

    Words {
        visible: !root.card
        text: root.chargers.cardTrouble || (root.chargers.cardBusy ? "Loading plugs and prices…" : "")
        color: root.chargers.cardTrouble ? root.c.danger : root.c.dim
    }
    Repeater {
        model: root.card ? root.card.operators : []
        delegate: Column {
            id: who
            required property var modelData
            // One price for all its plugs is told once
            readonly property bool same: modelData.plugs.every(p => JSON.stringify(p.cost) === JSON.stringify(modelData.plugs[0].cost))
            width: root.width
            spacing: 6
            Words { visible: text !== ""; text: who.modelData.name; color: root.c.title; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium }
            Repeater {
                model: who.modelData.plugs
                delegate: Column {
                    id: plug
                    required property var modelData
                    width: who.width
                    Item {
                        width: parent.width; height: left.height
                        Text {
                            id: left
                            textFormat: Text.PlainText
                            text: plug.modelData.words + "  ·  " + plug.modelData.kw + " kW"
                            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body; font.features: { "tnum": 1 }
                        }
                        Text {
                            anchors { left: left.right; leftMargin: 10; right: parent.right; baseline: left.baseline }
                            horizontalAlignment: Text.AlignRight; elide: Text.ElideRight
                            textFormat: Text.PlainText
                            text: root.free(plug.modelData)
                            color: root.tint(plug.modelData); font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium; font.features: { "tnum": 1 }
                        }
                    }
                    Words { visible: plug.modelData.broken > 0 && plug.modelData.broken < plug.modelData.total; text: plug.modelData.broken + " out of order" }
                    Words { visible: !who.same; text: root.cost(plug.modelData.cost) }
                }
            }
            Words { visible: who.same; text: root.cost(who.modelData.plugs[0].cost); color: who.modelData.plugs[0].cost ? root.c.text : root.c.dim }
            Words {
                visible: who.modelData.last > 0
                text: (who.modelData.unknown === who.modelData.total ? "Last update " : "Status changed ") + M.ago(root.now - who.modelData.last)
            }
            PlaceHours { visible: !!who.modelData.hours; width: parent.width; c: root.c; hours: who.modelData.hours || ({ raw: "", now: null, week: null, holiday: false }); unfolded: false }
            Words { visible: !who.modelData.hours; text: who.modelData.hours_differ ? "Opening hours vary by charger" : "Opening hours unknown" }
            Words { visible: who.modelData.phone !== ""; text: "Help: " + who.modelData.phone }
        }
    }
    Words { visible: !!root.card && root.chargers.cardTrouble !== ""; text: root.chargers.cardTrouble; color: root.c.danger }
    Words {
        visible: !!root.card
        // A source may have no states, or no prices
        readonly property string read: !root.card ? "" : [root.card.states_read ? "updated " + M.ago(root.now - root.card.states_read) : "", root.card.prices_read ? "prices " + M.ago(root.now - root.card.prices_read) : ""].filter(t => t).join(", ")
        text: root.card ? "Source: " + root.card.credit.text + ", " + root.card.credit.licence + (read ? ". " + read[0].toUpperCase() + read.slice(1) : "") : ""
        color: root.c.faint; font.pixelSize: Theme.size.caption
    }
}

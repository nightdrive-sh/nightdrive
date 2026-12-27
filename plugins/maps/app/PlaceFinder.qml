import QtQuick
import QtQuick.Window
import qs
import qs.kit

// A place searched for: a field, and under it what it finds as one types, near the view first. ↑ ↓ pick, ⏎ or a click gives
// it. The words stay in the field, picked, so / shows the same list again or begins a new search. The search over the map
// (SearchBox) and Home's and Work's address (HomeWorkCard) are made of it.
Item {
    id: root
    required property QtObject c
    required property QtObject lookup
    required property QtObject favourites       // found by their names too, before the rest
    property var view: null             // the map's, for what is near
    property alias field: field         // AppKeys' search
    property real room: 400             // the height it may take

    property var found: []
    property var offers: []             // the places an empty field shows: Home and Work for a route's end
    property var kinds: []              // the services it offers (Services), as buttons while the field is empty
    property var kindsOf: null          // function(text): those a text names, offered over what is found
    property var tripsOf: null          // function(text): the saved routes with it in their names, offered among what is found
    property var kindUse: null          // their order, by use (KindUse)
    property var ordered: []            // … as it was when they came into sight: it holds until they go
    property bool given: false          // the words are an address given to the app, not a kind
    readonly property var named: words && kindsOf && !given ? kindsOf(words).map(k => ({ name: k.label, kind: "Show on the map", brief: "", glyph: k.glyph, service: k })) : []
    readonly property var shown: words ? named.concat(found) : offers
    readonly property bool chips: field.activeFocus && !words && !offers.length && kinds.length > 0
    property string foundFor: ""        // the words `found` answers
    property string trouble: ""
    property int index: 0
    property bool first: false          // ⏎ before the answer: the first one once it comes
    readonly property string words: field.text.trim().replace(/\s+/g, " ")
    readonly property bool answered: foundFor === words && foundFor !== ""
    readonly property bool open: field.activeFocus && (chips || words ? !words || words.length > 1 && (shown.length > 0 || trouble !== "" || answered) : offers.length > 0)
    onWordsChanged: { given = false; if (!words) index = 0 }
    onChipsChanged: { if (chips) ordered = kindUse ? kindUse.order(kinds) : kinds; buttons.index = -1; buttons.all = false }
    onOffersChanged: if (!words) index = 0

    property string hint: "Search for a place or address"
    property bool routes: false         // its button for a route shows

    signal picked(var place)
    signal kindPicked(var kind)
    signal tripPicked(var trip)
    signal routeAsked()

    // An address given to the app (`maps open`): its first find is gone to. near: where a link says to look
    function find(text, near) { field.text = text; given = true; first = true; ask(near, true) }
    function ask(there, given) {
        wait.stop()
        if (words.length < 2) { asker.drop(); found = []; foundFor = ""; trouble = ""; first = false; return }
        const asked = words, v = there || view
        const near = v ? ["--at=" + v.lat + "," + v.lng, "--zoom=" + (v.zoom || 14)] : []
        asker.ask(lookup.args("search", ...near, "--", asked), (places, error) => {
            // An address given to the app is that address, not a favourite with it in its name
            const mine = favourites.named(asked, given), others = (places || []).filter(p => !mine.some(f => lookup.same(f, p)))
            // Under the best place found: a route's name has its ends' in it, and ⏎ after a town's means the town
            const trips = tripsOf && !given ? tripsOf(asked).map(d => ({ name: d.name, kind: d.kind, brief: d.brief, glyph: d.glyph, trip: d })) : []
            found = mine.concat(others.slice(0, 1), trips, others.slice(1))
            foundFor = error && !found.length ? "" : asked       // favourites are found offline too, and picked from as they are
            trouble = error
            index = 0
            if (first && found.length) go(0)
            else if (first && !field.activeFocus) field.forceActiveFocus()      // nothing found: said under the field
            first = false
        })
    }
    function go(i) {
        if (!shown[i]) return
        index = i
        if (shown[i].service) kindPicked(shown[i].service); else if (shown[i].trip) tripPicked(shown[i].trip); else picked(shown[i])
    }
    function enter() { if (chips) { if (buttons.index >= 0) buttons.press(buttons.index) } else if (answered || !words || index < named.length) go(index); else { first = true; ask() } }

    height: field.height + 14 + (chips ? buttons.height + 14 : open ? list.height + 9 : 0)
    clip: false

    Timer { id: wait; interval: 250; onTriggered: root.ask() }
    Ask { id: asker; command: root.lookup.command }

    AppSearchField {
        id: field
        c: root.c
        x: 14; y: 7
        width: parent.width - x - (clear.visible || way.visible ? 38 : 14)
        reach: 6
        placeholder: root.hint
        onTextChanged: { root.first = false; if (activeFocus || !text) wait.restart() }
        onActiveFocusChanged: if (activeFocus) Qt.callLater(() => {
            const i = Window.activeFocusItem
            if (field.activeFocus && i && i.selectAll) i.selectAll()
        })
        // Before AppKeys, which would leave the field on ⏎ and ↓, and move the map on ↑
        keyFilter: e => {
            const plain = !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier | Qt.ShiftModifier))
            const d = e.key === Qt.Key_Down ? 1 : e.key === Qt.Key_Up ? -1 : 0
            const side = e.key === Qt.Key_Right ? 1 : e.key === Qt.Key_Left ? -1 : d
            if (root.chips && side && plain) {
                e.accepted = true
                buttons.index = Math.max(0, Math.min(buttons.count - 1, buttons.index + side))
            } else if (d && plain) {
                e.accepted = true
                if (root.open && root.shown.length) root.index = Math.max(0, Math.min(root.shown.length - 1, root.index + d))
            } else if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && (root.words || root.open)) { e.accepted = true; root.enter() }
        }
    }
    AppIconButton {
        id: clear
        visible: field.text !== ""
        c: root.c
        anchors.right: parent.right; anchors.rightMargin: 9
        y: field.y + (field.height - height) / 2
        glyph: asker.busy ? "loader-circle" : "x"; spinning: asker.busy
        tip: "Clear"; tipAlign: "right"
        onClicked: { field.text = ""; root.ask(); field.forceActiveFocus() }
    }

    AppIconButton {
        id: way
        visible: root.routes && !clear.visible
        c: root.c
        anchors.right: parent.right; anchors.rightMargin: 9
        y: field.y + (field.height - height) / 2
        glyph: "route"; tip: "Directions"; keys: "⇧R"; tipAlign: "right"
        onClicked: root.routeAsked()
    }

    KindChips {
        id: buttons
        visible: root.chips
        c: root.c; kinds: root.chips ? root.ordered : []
        x: 14; y: field.y + field.height + 11
        width: parent.width - 28
        onPicked: kind => root.kindPicked(kind)
    }
    ListView {
        id: list
        visible: root.open && !root.chips
        x: 7; y: field.y + field.height + 9
        width: parent.width - 14
        height: root.shown.length ? Math.min(contentHeight, root.room - y - 9) : none.height
        clip: true
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        model: root.open ? root.shown : []
        currentIndex: root.index
        TouchScroll { view: list; enabled: list.interactive }
        delegate: PlaceRow {
            required property int index
            required property var modelData
            c: root.c
            place: modelData
            selected: root.index === index
            onClicked: root.go(index)
        }
        // The favourites are there, but the rest of the search failed
        footer: Text {
            visible: root.words !== "" && root.trouble !== "" && root.shown.length > 0
            width: list.width; height: visible ? implicitHeight : 0
            leftPadding: 9; rightPadding: 9; topPadding: 6; bottomPadding: 6
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.trouble
            color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Text {
            id: none
            visible: !root.shown.length
            width: parent.width
            leftPadding: 9; rightPadding: 9; topPadding: 6; bottomPadding: 10
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.trouble || "Nothing found."
            color: root.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
    }
}

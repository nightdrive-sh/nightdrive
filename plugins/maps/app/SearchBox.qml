import QtQuick
import QtQuick.Window
import qs
import qs.kit

// The search over the map: a field, and under it what it finds as one types, near the view first. ↑ ↓ pick, ⏎ or a click
// goes there. The words stay in the field, picked, so / shows the same list again or begins a new search.
AppFloatCard {
    id: root
    required property QtObject lookup
    required property QtObject favourites       // found by their names too, before the rest
    property var view: null             // the map's, for what is near
    property alias field: field         // AppKeys' search
    property real room: 400             // the height it may take

    property var found: []
    property string foundFor: ""        // the words `found` answers
    property string trouble: ""
    property int index: 0
    property bool first: false          // ⏎ before the answer: the first one once it comes
    readonly property string words: field.text.trim().replace(/\s+/g, " ")
    readonly property bool answered: foundFor === words && foundFor !== ""
    readonly property bool open: field.activeFocus && words.length > 1 && (found.length > 0 || trouble !== "" || answered)

    property string hint: "Search a place or an address"
    property bool routes: false         // its button for a route shows

    signal picked(var place)
    signal routeAsked()

    // An address given to the app (`maps open`): its first find is gone to. near: where a link says to look
    function find(text, near) { field.text = text; first = true; ask(near, true) }
    function ask(there, given) {
        wait.stop()
        if (words.length < 2) { asker.drop(); found = []; foundFor = ""; trouble = ""; first = false; return }
        const asked = words, v = there || view
        const near = v ? ["--at=" + v.lat + "," + v.lng, "--zoom=" + (v.zoom || 14)] : []
        asker.ask(lookup.args("search", ...near, "--", asked), (places, error) => {
            // An address given to the app is that address, not a favourite with it in its name
            const mine = favourites.named(asked, given), others = (places || []).filter(p => !mine.some(f => lookup.same(f, p)))
            found = mine.concat(others)
            foundFor = error && !found.length ? "" : asked       // favourites are found offline too, and picked from as they are
            trouble = error
            index = 0
            if (first && found.length) go(0)
            else if (first && !field.activeFocus) field.forceActiveFocus()      // nothing found: said under the field
            first = false
        })
    }
    function go(i) {
        if (!found[i]) return
        index = i
        picked(found[i])
    }
    function enter() { if (answered) go(index); else if (words) { first = true; ask() } }

    height: field.height + 14 + (open ? list.height + 9 : 0)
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
            if (d && plain) {
                e.accepted = true
                if (root.open && root.found.length) root.index = Math.max(0, Math.min(root.found.length - 1, root.index + d))
            } else if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && root.words) { e.accepted = true; root.enter() }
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
        glyph: "route"; tip: "The way from one place to another"; keys: "⇧R"; tipAlign: "right"
        onClicked: root.routeAsked()
    }

    ListView {
        id: list
        visible: root.open
        x: 7; y: field.y + field.height + 9
        width: parent.width - 14
        height: root.found.length ? Math.min(contentHeight, root.room - y - 9) : none.height
        clip: true
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        model: root.open ? root.found : []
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
            visible: root.trouble !== "" && root.found.length > 0
            width: list.width; height: visible ? implicitHeight : 0
            leftPadding: 9; rightPadding: 9; topPadding: 6; bottomPadding: 6
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.trouble
            color: root.c.danger; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
        Text {
            id: none
            visible: !root.found.length
            width: parent.width
            leftPadding: 9; rightPadding: 9; topPadding: 6; bottomPadding: 10
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: root.trouble || "Nothing found."
            color: root.trouble ? root.c.danger : root.c.dim; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
    }
}

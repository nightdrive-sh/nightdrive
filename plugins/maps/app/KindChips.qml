import QtQuick
import qs.kit
import "ServiceKinds.js" as K

// The kinds of service the empty search offers, each a button with its icon: about two rows of them, and More… for the rest
Flow {
    id: root
    required property QtObject c
    property var kinds: []              // in their order (KindUse)
    property int index: -1              // the one the arrows are on
    property bool all: false
    readonly property int fits: {
        made        // each button as it comes, whatever has the model made anew
        const w = kinds.map((k, i) => chips.itemAt(i)).filter(b => b).map(b => b.implicitWidth)
        return w.length < kinds.length ? kinds.length : K.fit(w, more.implicitWidth, width, spacing)
    }
    readonly property int shown: all ? kinds.length : fits
    readonly property int count: shown + (more.visible ? 1 : 0)       // what the arrows go over
    property int made: 0
    signal picked(var kind)
    // As a click on the one at i. More… leaves the arrows on the first one it brought, Less on More…
    function press(i) {
        if (i < shown) { picked(kinds[i]); return }
        const first = fits          // before the label changes: beside Less, which is narrower, one more may fit
        all = !all
        if (index >= 0) index = all ? first : fits
    }
    spacing: 6
    Repeater {
        id: chips
        model: root.kinds
        onItemAdded: root.made++
        delegate: AppButton {
            required property var modelData
            required property int index
            visible: index < root.shown
            c: root.c; glyph: modelData.glyph; label: modelData.label
            tinted: root.index === index
            onClicked: root.press(index)
        }
    }
    AppButton {
        id: more
        visible: root.fits < root.kinds.length
        c: root.c; label: root.all ? "Less" : "More…"
        tinted: root.index === root.shown
        onClicked: root.press(root.shown)
    }
}

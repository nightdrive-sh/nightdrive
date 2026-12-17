import QtQuick

// A plain click on a list's free space, where no row is (below the last one, a gap between them): blank(). An app with
// marks lets go of them there, as Finder and Nautilus do (#4949), so a click beside the list clears what Ctrl- and
// ⇧-click marked. Declared inside the ListView or GridView (view: it). Only a plain left click: ⇧ or Ctrl beside the
// rows keeps the marks, as a slip of the pointer in a range shouldn't lose it. The view's buttons and fields aren't in it,
// so a click on Trash or Move, which act on the marks, never lets them go first.
TapHandler {
    id: tap
    required property Item view
    signal blank()
    acceptedButtons: Qt.LeftButton
    acceptedModifiers: Qt.NoModifier
    // The content's coordinates, from the scene: the handler's own point is its parent's, which in a Flickable may be
    // the view or its contentItem
    function free(scenePos) {
        const p = view.contentItem.mapFromItem(null, scenePos.x, scenePos.y)
        return view.indexAt(p.x, p.y) < 0
    }
    onTapped: pt => { if (free(pt.scenePosition)) tap.blank() }
}

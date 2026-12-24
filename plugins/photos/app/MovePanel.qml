import QtQuick
import qs.kit
import "Words.js" as Words

// m: photos into a folder. ask(photos, then): then(folder, isNew), "" for none
AppMovePanel {
    id: root
    required property var store
    property var photos: []
    function ask(list, then) {
        photos = list
        begin(option => then(option.path, option.made === true))
    }
    heading: "Move " + Words.photos(photos.length) + " to"
    // The one all of them are in already, which isn't offered
    readonly property string here: {
        const f = photos.length ? Words.folder(photos[0].file) : ""
        return photos.every(p => Words.folder(p.file) === f) ? f : "\u0000"
    }
    rows: t => {
        const folders = store.folders.filter(f => f.kind === "folder")
        return [{ path: "", label: "Pictures, in no folder", glyph: "images" }]
            .concat(folders.filter(f => !f.hidden).map(f => ({ path: f.folder, label: f.folder, glyph: "folder" })),
                    [{ path: "Wallpapers", label: "Wallpapers", glyph: "wallpaper", note: "a copy" }],
                    folders.filter(f => f.hidden).map(f => ({ path: f.folder, label: f.folder, glyph: "eye-off", note: "hidden" })))
            .filter(o => o.path !== here && (!t || o.label.toLowerCase().includes(t)))
    }
    taken: t => store.folders.some(f => f.folder.toLowerCase() === t)
}

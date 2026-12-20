import QtQuick
import "GroupName.js" as GroupName

// What is done to the library's groups (#5455; lib/groups.py): prints put in one (Group…, Move to group, a drag onto a
// group's row, x and then v in a group's list), taken out, a group renamed and taken apart. Each with Undo in the toast,
// which puts every print back in the group it was in before. Nothing here touches a print's files: a group is only a
// name in each part's project.json.
QtObject {
    id: root
    required property var store
    required property var marks             // LibraryMarks
    required property var toast
    required property var prompt            // an AppPrompt

    // The prints a row stands for: a group's row its parts
    property var cut: []                    // the ids x cut, faded in the list until v moves them (#5531)
    function isCut(p) { const ps = prints([p]); return cut.length > 0 && ps.length > 0 && ps.every(x => cut.indexOf(x.id) >= 0) }

    function prints(rows) { return rows.reduce((a, p) => a.concat(p && p.kind === "group" ? p.parts : p ? [p] : []), []) }
    function ids(ps) { return ps.map(p => p.id) }
    // was: { id: the group it was in, "" for none }, as nightforge gives it: one command a group, then the ones in none
    function undo(was) {
        const by = {}
        for (const id in was) (by[was[id]] = by[was[id]] || []).push(id)
        for (const g in by) store.act(g ? ["group", "--id", "--", g].concat(by[g]) : ["ungroup", "--print", "--id", "--"].concat(by[g]))
    }
    function said(text, was) { toast.show(text, { action: "Undo", run: () => undo(was) }) }

    // Group…: a name for the ones given, the beginning they share offered
    function group(rows) {
        const ps = prints(rows)
        if (!ps.length) return
        prompt.ask(ps.length === 1 ? "A group for " + ps[0].name : "A group for " + ps.length + " prints",
                   GroupName.suggest(ps.map(p => p.name)), name => { if (name) moveTo(ps, name, true) })
    }
    function moveTo(rows, name, made) {
        const ps = prints(rows).filter(p => p.group !== name)
        if (!ps.length) return
        store.act(["group", "--id", "--", name].concat(ids(ps)), d => {
            marks.clear()
            // A group just made is picked where it is, in the library's list
            if (made && !store.group) store.picked = "group:" + d.name
            said(ps.length === 1 ? "Moved " + ps[0].name + " to " + d.name : (made ? "Grouped " : "Moved ") + ps.length + " prints" + (made ? " as " : " to ") + d.name, d.was)
        })
    }
    function takeOut(rows) {
        const ps = prints(rows).filter(p => p.group)
        if (!ps.length) return
        store.act(["ungroup", "--print", "--id", "--"].concat(ids(ps)), d => {
            marks.clear()
            said(ps.length === 1 ? "Took " + ps[0].name + " out of " + ps[0].group : "Took " + ps.length + " prints out of their group", d.was)
        })
    }
    function ungroup(name) {
        if (!name) return
        store.act(["ungroup", "--", name], d => {
            if (store.group === name) store.closeGroup()
            store.picked = Object.keys(d.was)[0] || ""
            said(name + " is taken apart: its prints stay", d.was)
        })
    }
    function rename(name) {
        if (name) prompt.ask("New name for the group", name, now => {
            if (now && now !== name) store.act(["group", "--name=" + now, "--", name], d => {
                store.renamedGroup(d.was, d.name)
                toast.show("Renamed to " + d.name, { action: "Undo", run: () =>
                    store.act(["group", "--name=" + d.was, "--", d.name], () => store.renamedGroup(d.name, d.was)) })
            })
        })
    }

    // x, then v where they go (#5531), as Notes moves its notes: in a group's list into that group, in the library out
    // of their groups. A print isn't copied: one file gives many copies on its page (c says so, WindowKeys)
    function cutRows(rows) {
        const ps = prints(rows)
        if (!ps.length) return
        cut = ids(ps)
        marks.clear()
        toast.show("Cut " + (ps.length === 1 ? ps[0].name : ps.length + " prints") + ": v in a group's list moves "
                   + (ps.length === 1 ? "it" : "them") + " there, in the library out of their group")
    }
    function paste() {
        const ps = cut.map(id => store.find(id)).filter(p => p)
        if (!cut.length) toast.show("Nothing cut: x cuts the picked print, or the marked ones")
        else if (!ps.length) { cut = []; toast.show("The prints cut are no longer there") }
        else if (store.query) toast.show("End the search first: v in a group's list, or in the library")
        else if (store.group && ps.every(p => p.group === store.group)) toast.show("Already in " + store.group + ": open another group, then v")
        else if (!store.group && ps.every(p => !p.group)) toast.show("In no group already: open a group, then v")
        else { cut = []; if (store.group) moveTo(ps, store.group, false); else takeOut(ps) }
    }
    // Esc: a cut let go, nothing moved; false when there was none
    function uncut() { if (!cut.length) return false; cut = []; return true }
}

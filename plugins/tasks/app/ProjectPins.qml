import QtQuick
import Quickshell
import Quickshell.Io
import "Status.js" as Status

// Projects pinned to the sidebar (#3908, lib/pin.py): Pin / Unpin from a project's menu, one moved among the pinned or
// among the rest (#4817: ⌥↑ ⌥↓ in the sidebar, or a drag, which over More's heading pins or unpins it), and More, under
// which the rest fold once there are many (Status.projectRows). Whether More is open is this computer's, kept in a file
// of the window's own; the pins and places are files in the projects' folders, which the Hub syncs.
// A project not pinned that is on show stays under a closed More (keep): ⌘K went to it, or More was closed over it.
// It goes when another view is picked. An archived project (#3945) shows the same way when ⌘K or Archived's page (#5910) goes to it.
QtObject {
    id: root
    required property var app           // the window: view, sources, pickSource(), refind(), load()
    required property var cli
    required property var toast
    required property var undos
    property var slide: null            // the sidebar's ListSlide: ⌥↑ ⌥↓ slide the project there (#5162)
    property bool open: false
    property string keep: ""
    readonly property var fold: ({ open: open, keep: keep })

    readonly property FileView file: FileView {
        path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/nightdrive/tasks-sidebar.json"
        blockLoading: true                  // read before the first frame, so More doesn't open after it
        printErrors: false                  // none before the first change
    }
    Component.onCompleted: { try { open = !!JSON.parse(file.text()).moreOpen } catch (e) {} }

    function toggle() {
        const was = app.view
        if (open && was.kind === "list" && !was.pinned) keep = was.id
        if (open && was.kind === "archived") keep = Status.KEEP_ARCHIVED
        open = !open
        if (open) keep = ""
        file.setText(JSON.stringify({ moreOpen: open }) + "\n")
        app.refind(was)
    }

    // ⌘K, `tasks open LIST`: a project by its id, shown under a closed More if it is folded there
    function show(id) {
        let i = app.sources.findIndex(s => s.kind === "list" && s.id === id)
        if (i < 0) {
            keep = id
            i = app.sources.findIndex(s => s.kind === "list" && s.id === id)
        }
        if (i >= 0) app.pickSource(i)
    }
    // Archived's page (#5910), its row shown under a closed More too
    function showArchived() {
        const at = () => app.sources.findIndex(s => s.kind === "archived")
        if (at() < 0) keep = Status.KEEP_ARCHIVED
        if (at() >= 0) app.pickSource(at())
    }
    // pickSource's row: another view than the kept one lets it fold again. The row's index after that, as the rows
    // under it move up
    function picked(row) {
        if (!keep || row.kind === "list" && row.id === keep || row.kind === "archived" && keep === Status.KEEP_ARCHIVED) return -1
        keep = ""
        return app.refind(row)
    }

    function run(args, said, command) {
        cli.run([command || "list-pin", "--json"].concat(args), (d, err) => {
            if (!d) { toast.show(err, { danger: true }); if (slide) slide.forget(); return }
            app.load()
            if (d.undo) undos.push({ sid: d.undo, id: "", list: "" }, said ? said(d) : "")
        })
    }
    function pin(l, on) {
        run(on ? ["--", l.id] : ["--off", "--", l.id],
            d => d.name + (on ? " pinned to the sidebar" : " unpinned"))
    }
    // Archive (#3945, lib/archive.py): out of the sidebar, Today and Upcoming, and unpinned. The one on show gives its
    // place to Today, else it would stay as kept; one brought back stays on show, now in its place
    function archive(l, on) {
        if (on && app.view.kind === "list" && app.view.id === l.id) {
            keep = ""
            app.pickSource(app.sources.findIndex(s => s.kind === "today"))
        }
        run(on ? ["--", l.id] : ["--off", "--", l.id],
            d => d.name + (on ? " archived: it is under Archived in the sidebar" : " back from the archive"), "list-archive")
    }
    // ⌥↑ (-1) ⌥↓ (+1) in the sidebar: the project on show, in its own group: the pinned or the rest
    function step(d) {
        const v = app.view
        if (v.kind !== "list") { toast.show("Only projects move"); return }
        if (v.archived) { toast.show("An archived project has no place in the sidebar"); return }
        // Under a closed More it shows alone (keep): it would move among rows out of sight
        if (!v.pinned && app.sources.some(s => s.kind === "more" && !s.open)) { toast.show("Open More to move it"); return }
        if (slide) slide.remember("list:" + v.id)
        run((v.pinned ? [] : ["--off"]).concat(["--to", d < 0 ? "up" : "down", "--", v.id]), null)
    }
    // A project's row dropped in the sidebar: to is Status.dropPlace's. Said only when it was pinned or unpinned by it
    function moveTo(row, to) {
        const was = row.pinned > 0
        run((to.off ? ["--off"] : []).concat(to.other ? [to.after ? "--after" : "--before", to.other] : [], ["--", row.id]),
            was !== to.off ? null : d => d.name + (to.off ? " unpinned" : " pinned to the sidebar"))
    }
}

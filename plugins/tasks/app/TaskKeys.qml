import QtQuick
import qs.kit

// The main window's keys: the shared ones from the kit's AppKeys (#5691), here only what they do, and Tasks' own. The keys
// are in one of five places: the sidebar (Tab), whose moving keys pick its views and whose others change the projects
// (ListEdits); a task's page (PageKeys, a task's own window has them too); Quick tasks; the archived projects; and the list, where m writes to
// a project's manager and the marked tasks go before the picked one. Their sheet: KeyHelp.qml.
AppKeys {
    id: root
    required property var win           // the window: openTask, picked(), pane, move() …
    required property var taskPage
    required property var toast
    readonly property string here: inSidebar ? "side" : win.openTask ? "page" : ["quick", "archived"].indexOf(win.view.kind) >= 0 ? win.view.kind : "list"

    app: "tasks"
    goTo: win.jumper                    // ⌘K (JumpMenu): from the message fields too
    marks: false                        // the app's own (Marks, #3928), by select below
    sheetTakes: false                   // with the sheet up a key does its own thing too
    inSidebar: win.pane === "side"      // Tab on a page puts the keys in the sidebar beside it (#5667)
    // A menu or a panel over the window, the note written in and the search's field have keys of their own
    enabled: !win.keysAway && pageKeys.within(list)
    Keys.enabled: enabled
    overPanel: ["claude"]               // from the note too; turnPm knows when not
    inFields: ["⌘End", "Ctrl D", "Ctrl ⇧D", "Ctrl L"]
    ownRepeats: ["s", "⇧J", "⇧K", "⌥↑", "⌥↓", "⌥←", "⌥→", "undo"]

    readonly property PageKeys pageKeys: PageKeys {
        app: root.win; page: root.taskPage; edits: root.win.edits; runs: root.win.work; clip: root.win.clip
        task: () => root.win.openTask || root.win.picked()
        leave: esc => { root.win.openId = "" }
        finished: () => { root.win.openId = "" }
    }
    function task() { return pageKeys.task() }

    // Wherever the keys are ------------------------------------------------------------------------------------------
    readonly property var anyplace: ({
        "new": () => win.jumper.newTask(""),            // in this project, or the page's task's (#3897)
        newFolder: () => win.listOps.create(),          // a project: the sidebar's folders (#4248)
        search: () => win.openSearch(""),
        undo: () => win.undos.undo(),
        claude: () => { if (pageKeys.within(list)) win.turnPm() },
        reload: () => win.load(),
        settings: () => win.openSettings(),
        sidebar: () => win.toggleSidebar(),
        // 1–9 and Ctrl ↑ ↓ close a page, and open the view on show anew
        views: i => i < win.sources.length ? win.pickSource(i) : pass,
        stepView: d => win.sideMove(d),
        quit: () => {}                                  // ⌘Q is Hyprland's: closing the window only hides Tasks (#3967)
    })
    readonly property var anyOwn: ({
        "⌘End": () => win.threadToEnd() ? undefined : pass,         // the conversation to its newest line (#4948)
        // Back and forward through the places the window has been, as the mouse's buttons (#3976)
        "⌥←": () => win.stepHistory(-1), "⌥→": () => win.stepHistory(1)
    })
    // The task on the page or picked in the list. Land is a Ctrl key as it changes the checkout's branch: a stray l can't
    readonly property var land: ({ "Ctrl L": () => landTask(task()) })

    // The sidebar ----------------------------------------------------------------------------------------------------
    navDoes: pageKeys.guarded(Object.assign({}, anyplace, {
        move: d => win.sideMove(d),
        ends: last => win.pickSource(last ? win.sources.length - 1 : 0),
        open: () => win.toList(), back: () => win.toList(), panes: () => win.toList(), close: () => win.toList(),
        rename: () => win.listOps.rename(win.view),
        "delete": () => win.listOps.remove(win.view),
        // ⌘C alone: the text selected on the page beside it, or its number
        copy: (i, t) => t === "c" ? pass : pageKeys.taskDoes.copy([], t)
    }), sheet)
    navOwn: Object.assign({}, anyOwn, {
        "⌥↑": () => win.pinner.step(-1), "⌥↓": () => win.pinner.step(1),        // a project moved (#3908, #4817)
        "⇧⏎": () => win.toList(),
        // n is a new task here too: h ← Tab land here so often that n making a project instead surprised (#4264)
        a: () => win.listOps.create(), "⇧N": () => win.listOps.create(),
        "⇧A": () => { win.toList(); win.openActions() },    // its Actions, whose button is the list's (#5013)
        Space: () => win.pinner.toggle(),                   // More, open or closed (#3908)
        // The keys stay here after a project is picked: m i to its Project Manager as from its list (#5397), or to the
        // page beside, which covers the manager
        m: () => toMessage(), i: () => toMessage(),
        "⇧M": () => { if (win.view.kind === "list" && !win.openTask) win.togglePm() },
        "⌘Del": () => win.listOps.remove(win.view)
    })
    function toMessage() { if (win.openTask) win.focusMessage(); else win.focusPm() }

    // A task's page --------------------------------------------------------------------------------------------------
    readonly property var pageDoes: Object.assign({}, pageKeys.does, {
        panes: t => t === "⇧Tab" ? taskPage.swapPane() : win.switchPane()
    })
    readonly property var pageOwn: Object.assign({}, pageKeys.own, land, {
        "⇧O": () => { const t = task(); win.openId = ""; win.openWindow(t) }        // the list back here (#4051)
    })

    // Quick tasks (#4489): its rows are no tasks, so only moving, opening and running; Ctrl+D clears -----------------
    readonly property var quickDoes: ({
        move: d => win.quick.move(d),
        ends: last => { win.quick.current = last ? win.quick.rows.length - 1 : 0 },
        open: () => { const q = win.quick.picked(); if (q) win.quick.open(q, n => win.openNumber(n)) },
        back: () => win.switchPane(), panes: () => win.switchPane(),
        copy: (rows, t) => { if (t === "c") return pass; AppSelection.copy() }
    })
    readonly property var quickOwn: ({
        r: () => { const q = win.quick.picked(); if (q && q.cmd) win.quick.run(q) },
        "⇧N": () => win.listOps.create(),
        "Ctrl D": () => { const q = win.quick.picked(); if (q) win.quick.clear(q) }
    })

    // The archived projects (#5910): opened, and changed as in the sidebar; a brings one back, as in Inbox's archive -
    readonly property var archivedDoes: ({
        move: d => win.archive.move(d),
        ends: last => win.archive.to(last ? win.archive.count - 1 : 0),
        open: () => { const l = win.archive.picked(); if (l) win.archive.opened(l) },
        back: () => win.switchPane(), panes: () => win.switchPane(),
        rename: () => win.listOps.rename(win.archive.picked()),
        "delete": () => win.listOps.remove(win.archive.picked()),
        copy: (rows, t) => { if (t === "c") return pass; AppSelection.copy() }
    })
    readonly property var archivedOwn: ({
        a: () => { const l = win.archive.picked(); if (l) win.archive.unarchive(l) },
        "⇧N": () => win.listOps.create()
    })

    // The list -------------------------------------------------------------------------------------------------------
    readonly property var listDoes: Object.assign({}, pageKeys.taskDoes, {
        // ↓ j past the last task: on to the Project Manager beside it (#5397), its question's first button while it
        // asks, else its field (↑ there comes back); a held key stops at the last task
        move: d => {
            if (d > 0 && !held && win.pmBeside && (!win.shown.length || win.keys && win.current >= win.shown.length - 1)) win.focusPm()
            else win.move(d)
        },
        ends: last => win.moveTo(last ? win.shown.length - 1 : 0),
        // → l with no row on show (a view just picked with 1–9, or a click on the sidebar) step into the list (#4434)
        open: (row, i, t) => {
            const at = win.picked()
            if (at) win.open(at)
            else if (t === "→" || t === "l") win.toList()
        },
        back: () => win.switchPane(), panes: () => win.switchPane(),
        select: t => t === "⌘a" ? win.marks.all() : t === "s" ? win.marks.toggle() : win.marks.markMove(t === "⇧↑" ? -1 : 1),
        "delete": () => { if (win.marks.count) win.edits.trashAll(win.marks.tasks); else win.edits.trash(win.picked()) },
        cut: () => win.clip.cut(win.picked()),
        paste: () => win.clip.paste(),                  // the cut ones into the project on show (#4125)
        // The marks before the search, and the cut after it: a cut there goes on
        close: () => {
            if (win.marks.count) win.marks.clear()
            else if (win.searching) win.closeSearch()
            else if (win.clip.count) win.clip.clear()
            else return pass
        }
    })
    readonly property var listOwn: Object.assign({}, pageKeys.taskOwn, land, {
        "⇧J": () => win.marks.markMove(1), "⇧K": () => win.marks.markMove(-1),
        "⌥↑": () => win.mover.step(-1), "⌥↓": () => win.mover.step(1),
        PgDn: () => win.move(6), PgUp: () => win.move(-6),
        "⇧⏎": () => start(),
        "⇧O": () => { if (task()) win.openWindow(task()) },     // as a double click (#4051)
        // Claude asked about the picked one (Jari, #3918): one picked but hidden (the search's first) shows first
        a: () => { if (!win.picked() && win.current >= 0) win.moveTo(win.current); win.askAbout(win.picked()) },
        "⇧P": () => { if (task()) { win.open(task()); win.work.start("plan") } },
        t: () => { if (task()) win.work.tryIt(task(), null) },      // as the row's button (#4146); its menu in the middle
        // A project's manager (PmPane, #3886): m i write to it, ⇧S starts it (#4039; s selects, #4244)
        m: () => win.focusPm(), i: () => win.focusPm(),
        "⇧S": () => win.startPm(),
        "⇧M": () => { if (win.view.kind === "list") win.togglePm() },
        "⇧A": () => win.openActions(),                  // the project's (#5013)
        f: () => win.pickKindFilter(),                  // only bugs, features or ideas (#3898)
        Space: () => win.inners.toggle(task()),         // the inner tasks, open or closed under it (#4120, #4175)
        "⇧N": () => win.listOps.create(),
        // Done, or open again (#4097: x is to cut; ⌘D is the desktop's Drawer). A plan ready is accepted instead (#4121)
        "Ctrl D": () => { if (win.marks.count) win.edits.toggleDoneAll(win.marks.tasks); else win.edits.finish(task()) },
        // Seen (#4941): a reply or a broken turn out of Needs you with the task left open; the marked ones that can be
        "Ctrl ⇧D": () => win.edits.acknowledge(win.marks.count ? win.marks.tasks : task()),
        "⌘Del": () => act("delete", "")
    })
    // ⇧⏎ starts the task where it is, the list staying on show (#3910): Do task, or Continue when it has a session. One
    // that is working is left alone, so the key can't stop it from the list. With marks, all of them (#5089)
    function start() {
        const t = task()
        if (win.marks.count) win.work.startAll(win.marks.tasks)
        else if (t && (win.states[t.id] || {}).running) toast.show("#" + t.number + " is already working")
        else if (t) win.work.start("do", t)
    }

    does: pageKeys.guarded(Object.assign({}, anyplace, here === "page" ? pageDoes : here === "quick" ? quickDoes : here === "archived" ? archivedDoes : listDoes), sheet)
    own: Object.assign({}, anyOwn, here === "page" ? pageOwn : here === "quick" ? quickOwn : here === "archived" ? archivedOwn : listOwn)

    // Land as its button does (TaskRuns.land), which shows only while the branch waits and no turn runs; else says why
    function landTask(task) {
        if (!task) return
        if (!task.to_land || task.done) toast.show("#" + task.number + " has nothing waiting to land")
        else if ((win.states[task.id] || {}).running) toast.show("#" + task.number + " is working: it lands once its turn ends")
        else win.work.land(task)
    }
}

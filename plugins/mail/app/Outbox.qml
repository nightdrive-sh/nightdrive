import QtQuick
import Quickshell
import Quickshell.Io

// What has left the writing window and goes on in the background: Send closes the window at once and the message goes
// from here, and a message closed is saved in Drafts from here. Each job is { id, what ("send" or "save"), f (the
// writing window's fields), heading, replyId, forwardId, state ("waiting" for a save under way, "sending" or "failed"),
// error, kept (it is in Drafts), asked (a notification with buttons is up) }.
// A job is on disk before its window is gone, and lib/outgoing.py does it in a process of its own: Mail may reload, quit
// or crash meanwhile (#4711), and the next one takes the jobs up again (load). A message that fails is saved in Drafts; if
// that fails too, its file stays until it goes or is opened, and "kept in Drafts" is never said of it.
// The main window's sidebar (SendStatus.qml) offers Try again and Open, and with only the writing window (a mailto:
// link, `nightmail new`) a notification does: mail.send.failed's default rule, which the user can mute or replace.
QtObject {
    id: box
    required property QtObject nm
    property var jobs: []
    readonly property var failedJob: jobs.find(j => j.state === "failed") ?? null
    // Mail doesn't quit under these. A failed one is in Drafts or on disk, so it doesn't hold Mail, only its buttons do
    readonly property bool busy: jobs.some(j => j.state !== "failed" || j.asked)
    // With no main window to show it in, a failure is a notification (set by shell.qml: the main window's visibility)
    property bool notifyFailures: false

    signal sent(var job)                // shell.qml tags what was answered and reloads
    signal saved(var job)
    signal warned(string text)          // it went, but not all went well: shell.qml's toast
    signal idle()                       // nothing is under way any more: Mail without its windows may quit
    // Writing.qml's: takes a failed job back into the writing window, and answers whether it did. byItself: nobody asked
    property var take: (job, byItself) => false

    readonly property string sound: Quickshell.env("HOME") + "/.local/share/nightdrive/sounds/mail/sent.wav"
    readonly property string player: Quickshell.env("HOME") + "/.config/hypr/scripts/sounds"
    readonly property string dir: Quickshell.env("HOME") + "/.local/state/nightdrive/mail-outbox/"
    readonly property string outgoing: Quickshell.shellDir + "/../lib/outgoing.py"

    // Jobs are found again by id: a var property may hand back a copy of the object, not the same one. An id is one
    // attempt's: trying again gives a new one, so whatever was asked about the last (a notification still up) is void.
    function newId() { return Date.now() + "-" + Math.random().toString(36).slice(2, 10) }
    function get(id) { return jobs.find(j => j.id === id) }
    function update(id, change) { jobs = jobs.map(j => j.id === id ? Object.assign({}, j, change) : j) }
    function drop(id) { forget(id); jobs = jobs.filter(j => j.id !== id); settled() }
    function settled() { if (!busy) idle() }

    // Written before this returns: the window that held the message may be gone right after
    readonly property Component file: Component { FileView { blockWrites: true; atomicWrites: true; preload: false } }
    function store(job) {
        const v = file.createObject(box, { path: dir + job.id + ".json" })
        v.setText(JSON.stringify({ what: job.what, f: job.f, heading: job.heading, replyId: job.replyId, forwardId: job.forwardId }))
        v.destroy()
    }
    // Detached: Mail may quit on the same turn
    function forget(id) { Quickshell.execDetached(["rm", "-f"].concat(["json", "begun", "done", "heard"].map(x => dir + id + "." + x))) }

    // The sent sound plays as Send is pressed, not once the message has gone: a failure says so on its own ("Not sent").
    // The job waits for start(), when a save of it is under way: it must replace the copy that save makes.
    function add(what, f, heading, replyId, forwardId) {
        if (what === "send") chime()
        const job = { id: newId(), what: what, f: f, heading: heading, replyId: replyId, forwardId: forwardId,
                      state: "waiting", error: "", kept: false, asked: false }
        store(job)
        jobs = jobs.concat([job])
        return job.id
    }
    function start(id, draftId) {
        if (draftId) { update(id, { f: Object.assign({}, get(id).f, { draft_id: draftId }) }); store(get(id)) }
        run(id)
    }
    function run(id) {
        update(id, { state: "sending", error: "" })
        nm.python(outgoing, ["run", id], r => ended(id, r))
    }
    function ended(id, r) {
        const job = get(id)
        if (!job) return
        if (r.gone && job.loaded) { drop(id); return }          // the Mail before this one finished with it meanwhile
        if (r.gone) r = { unwritten: true, error: "Mail couldn't write the message to disk (" + dir + ")" }
        // Tagged before it leaves the list: without its windows, an empty list quits Mail. A message that went is never
        // "Not sent" (Try again would send it again): what failed after it went (a recipient refused, no copy in Sent) is
        // said beside it
        if (!r.error) {
            if (r.warning) warn(job, r.warning)
            if (job.what === "send") sent(job); else saved(job)
            drop(id)
            return
        }
        failed(id, r)
        // A message that couldn't be saved, as its window closed or here, comes back in it, when it can
        if ((job.what === "save" || r.unwritten) && open(get(id), true)) return
        if (notifyFailures) { update(id, { asked: true }); ask(get(id)) }
        settled()
    }
    function failed(id, r) {
        const f = get(id).f
        update(id, { state: "failed", error: r.error + (r.note ? "\n" + r.note : ""), kept: !!r.kept,
                     f: r.kept ? Object.assign({}, f, { draft_id: r.kept }) : f })
    }

    // The sidebar's and the notification's: both may be up for one job, so only one that is still failed
    function retry(job) {
        const j = job && get(job.id)
        if (!j || j.state !== "failed") return
        const next = Object.assign({}, j, { id: newId(), state: "sending", asked: false, loaded: false })
        store(next)
        jobs = jobs.map(x => x.id === j.id ? next : x)
        forget(j.id)
        run(next.id)
    }
    function open(job, byItself) {
        const j = job && get(job.id)
        if (!j || j.state !== "failed" || !take(j, !!byItself)) return false
        drop(j.id)
        return true
    }
    // The main window closes, or a notification is dismissed: what is in Drafts waits there, the rest here
    function leave() { for (const j of jobs.filter(j => j.state === "failed" && j.kept && !j.asked)) drop(j.id) }
    function dismissed(id) {
        const j = get(id)
        if (!j || j.state !== "failed") return
        if (j.kept) { drop(id); return }
        update(id, { asked: false })
        settled()
    }

    // What an earlier Mail, or this one before a reload, left under way
    function load() {
        nm.python(outgoing, ["list"], list => {
            if (!Array.isArray(list)) return
            for (const j of list) {
                if (get(j.id)) continue
                jobs = jobs.concat([{ id: j.id, what: j.what, f: j.f, heading: j.heading || "", replyId: j.replyId || "",
                                      forwardId: j.forwardId || "", state: "sending", error: "", kept: false, asked: false, loaded: true }])
                if (j.done && j.done.error) failed(j.id, j.done)
                else run(j.id)
            }
        })
    }

    // The sound plays as notifications' do (hypr/scripts/sounds: on headphones or the Mac's speakers, at their
    // volume), and not under Do Not Disturb, which the desktop's Quickshell holds.
    function chime() {
        Quickshell.execDetached(["bash", "-c", '[[ $(qs ipc call notifications getDnd 2>/dev/null) == true ]] || exec "$1" file "$2"',
                                 "chime", player, sound])
    }

    function title(job) { return (job.what === "save" ? "Not saved: " : "Not sent: ") + (job.f.subject || "(no subject)") }
    function where(job) { return job.kept ? "It is kept in Drafts." : "It couldn't be saved in Drafts: Mail keeps it until it can." }
    readonly property Component notice: Component {
        Process {
            id: p
            property var job
            running: true
            command: ["notify-send", "--app-name=Mail", "--icon=nightmail", "--hint=string:desktop-entry:nightmail", "--urgency=critical",
                      "--hint=string:x-nightdrive-glyph:mail",
                      "--action=default=Open", "--action=retry=Retry", "--wait",
                      box.title(job), job.error + "\n" + box.where(job)]
            stdout: StdioCollector {
                onStreamFinished: {
                    const a = text.trim()
                    if (a === "retry") box.retry(p.job)
                    else if (a !== "default" || !box.open(p.job)) box.dismissed(p.job.id)
                    p.destroy()
                }
            }
        }
    }
    function notify(job) { notice.createObject(box, { job: job }) }

    // Someone the message didn't reach, or no copy in Sent, is never silent: in the window when it shows, else a
    // notification
    function warn(job, text) {
        if (!notifyFailures) { warned(text); return }
        Quickshell.execDetached(["notify-send", "--app-name=Mail", "--icon=nightmail", "--hint=string:x-nightdrive-glyph:mail",
                                 (job.what === "save" ? "Saved: " : "Sent: ") + (job.f.subject || "(no subject)"), text])
    }

    // The notification is mail.send.failed's default rule, shown here (the catalogue's shown_by: its buttons answer the
    // job): muted, or replaced by a rule of the user's (`signals shows` exits 1), it doesn't come and the job is left
    // as if dismissed. The script is the one of the Nightdrive Mail came with, whose catalogue
    // has the entry; any other answer (no Nightdrive, an error) shows it, so a failure is never silent (#3799).
    readonly property string signals: Quickshell.shellDir + "/../../../config/hypr/scripts/signals"
    readonly property Component asking: Component {
        Process {
            id: q
            property var job
            running: true
            command: ["bash", "-c", 's=$1; [ -x "$s" ] || s=$HOME/.config/hypr/scripts/signals; '
                      + '"$s" shows mail.send.failed --json "$2" >/dev/null 2>&1; [ $? != 1 ]',
                      "shows", box.signals, JSON.stringify({ to: [q.job.f.to, q.job.f.cc].filter(t => t).join(", "),
                          subject: q.job.f.subject || "(no subject)", account: q.job.f.account || "", error: q.job.error })]
            onExited: code => {
                if (code === 0) box.notify(q.job)
                else box.dismissed(q.job.id)
                q.destroy()
            }
        }
    }
    function ask(job) { if (job.what === "save") notify(job); else asking.createObject(box, { job: job }) }
}

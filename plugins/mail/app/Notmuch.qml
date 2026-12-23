import QtQuick
import Quickshell
import Quickshell.Io
import "blanks.js" as Blanks
import "flowed.js" as Flowed
import "html.js" as Html
import "order.js" as Order
import "parts.js" as Parts
import "quotes.js" as Quotes

// The only part that talks to notmuch, and the only Quickshell import besides the window:
// a later native host replaces this file and keeps the same functions.
QtObject {
    id: nm

    readonly property Component proc: Component {
        Process {
            id: p
            property var done: null
            // Text for its stdin (compose.py's send and draft): a message is past what one argument may hold (the
            // kernel's 32 pages, 128 KiB on x86), and such a command doesn't start at all
            property var input: null
            property bool begun: false
            running: true
            stdinEnabled: input !== null
            onStarted: { begun = true; if (input !== null) { write(input); stdinEnabled = false } }
            // A command that doesn't start never finishes its stream: done gets "" now, so a save or send waiting on it
            // (AutoSave's busy, the outbox) hears of it rather than waiting until Mail restarts
            onRunningChanged: if (!running && !begun) { begun = true; if (p.done) p.done(""); p.destroy() }
            stdout: StdioCollector {
                onStreamFinished: {
                    if (p.done) p.done(text)
                    p.destroy()
                }
            }
        }
    }

    function run(args, done) {
        proc.createObject(nm, { command: ["notmuch"].concat(args), done: done })
    }

    // How many threads or messages (output) each query finds, in one run; null when notmuch didn't answer them all
    function counts(output, queries, done) {
        proc.createObject(nm, { command: ["notmuch", "count", "--batch", "--output=" + output], input: queries.join("\n") + "\n",
                                done: t => {
                                    const n = t.trim().split("\n").map(x => parseInt(x))
                                    done(n.length === queries.length && !n.some(isNaN) ? n : null)
                                } })
    }

    // A read that comes back with no JSON is tried again (tries times, retryMs apart): while notmuch new indexes a big
    // sync, or a tag is written, a reader can fail (Xapian's DatabaseModifiedError) and print nothing. Then parse(t)
    // throws, and done gets fallback only after the last try.
    readonly property int tries: 4
    readonly property int retryMs: 400
    readonly property Component later: Component { Timer { running: true; onTriggered: destroy() } }
    function json(args, parse, fallback, done, left) {
        run(args, t => {
            let v
            try { v = parse(t) } catch (e) {
                if ((left ?? tries) > 1) {
                    const timer = later.createObject(nm, { interval: retryMs })
                    timer.triggered.connect(() => json(args, parse, fallback, done, (left ?? tries) - 1))
                } else {
                    console.warn("notmuch " + args[0] + " failed: " + e + (t.trim() === "" ? " (no output)" : ""))
                    done(fallback)
                }
                return
            }
            done(v)
        })
    }

    // Threads matching the query, newest first, each with attachments: true when a message in it has a file attached.
    // null when notmuch couldn't answer: a list that failed to come isn't an empty one. Without date_relative ("5 mins.
    // ago"), which nothing shows and which would make every read's rows new (shell.qml's setThreads).
    function search(query, done) {
        json(["search", "--format=json", "--limit=500", query],
             t => JSON.parse(t).map(x => Object.assign(x, { subject: oneLine(x.subject), authors: authors(x.authors), date_relative: undefined })),
             null, rows => { if (rows) attachments(rows, done); else done(null) })
    }

    // notmuch tags a message "attachment" when a part of it is sent as one (signature and other inline pictures
    // aren't), but an invitation's invite.ics is one too: a message whose only files are calendar ones doesn't count,
    // unless a PDF (an agenda) came with it. The same query is in lib/browse.py (FILES), for `nightmail search`.
    readonly property string files: "tag:attachment and not ((mimetype:application/ics or mimetype:text/calendar)"
                                    + " and not mimetype:application/pdf)"
    // Only the threads already tagged are asked about (a few dozen ids, ~25 ms), so a folder of thousands costs the
    // same. If notmuch can't answer, the tag alone decides.
    function attachments(rows, done) {
        const maybe = rows.filter(r => r.tags.indexOf("attachment") >= 0)
        for (const r of rows) r.attachments = false
        if (!maybe.length) { done(rows); return }
        json(["search", "--format=json", "--output=threads",
              "(" + maybe.map(r => "thread:" + r.thread).join(" or ") + ") and " + files],
             t => JSON.parse(t), null, ids => {
                 for (const r of maybe) r.attachments = !ids || ids.indexOf(r.thread) >= 0
                 done(rows)
             })
    }

    // notmuch lists the authors of the messages the query matched, then "| " and the rest's (e.g. your own reply in
    // Sent): the list shows them all as one list, each name once.
    function authors(s) {
        const names = []
        for (const n of (s || "").split(/\s*[,|]\s*/))
            if (n && names.indexOf(n) < 0) names.push(n)
        return names.join(", ")
    }

    // Some senders fold a header with stray spaces or end it in line breaks, which keeps a Text from eliding it.
    function oneLine(s) {
        return (s || "").replace(/\s+/g, " ").trim()
    }

    // The thread's messages by date, oldest first and without deleted drafts (order.js), each { from, to, cc, bcc, date,
    // subject, tags, body } with the body as plain text.
    function show(thread, done) {
        json(["show", "--format=json", "--include-html", "--entire-thread=true", "thread:" + thread],
             t => { const out = []; flatten(JSON.parse(t), out); return Order.order(out) }, [], list => unflow(list, done))
    }

    // A format=flowed text's paragraphs joined (flowed.js, #3321). notmuch's JSON leaves Content-Type's parameters
    // out, so lib/flowed.py reads the header from the file, for the messages whose text looks flowed (a line ending
    // in a space goes on in the next): most mail isn't asked about. If it can't answer, the lines stay as they are.
    readonly property string flowReader: composer.replace(/compose\.py$/, "flowed.py")
    function unflow(list, done) {
        const maybe = list.filter(m => m.flowable)
        for (const m of list) delete m.flowable
        if (!maybe.length) { done(list); return }
        // (reduce, not flatMap: Qt's engine has no flatMap)
        const pairs = maybe.reduce((a, m) => a.concat([m.id, m.file]), [])
        proc.createObject(nm, { command: ["python3", flowReader].concat(pairs), done: t => {
            let r = {}
            try { r = JSON.parse(t) } catch (e) {}
            for (const m of maybe)
                if (r[m.id] !== undefined) { m.body = Blanks.tidy(plainText(Flowed.unflow(m.plain, r[m.id]))); m.textCut = Quotes.cut(m.body) }
            for (const m of maybe) delete m.plain
            done(list)
        } })
    }

    // Mail's own command (bin/nightmail), e.g. for Claude's card: its output as text. input: text for its stdin
    function nightmail(args, done, input) {
        proc.createObject(nm, { command: [Quickshell.shellDir + "/../bin/nightmail"].concat(args), input: input ?? null,
                                done: done })
    }

    // The writing side (lib/compose.py): every command answers with one JSON object.
    // lib/ is beside Mail's config (app/), where Qt.resolvedUrl doesn't reach: Quickshell keeps URLs inside the config
    readonly property string composer: Quickshell.shellDir + "/../lib/compose.py"
    // input: text for its stdin (send's and draft's JSON: `compose.py send` with none on the command line)
    function compose(args, done, input) { python(composer, args, done, input) }
    // Mail's Python scripts each answer with one JSON object: done (when given) gets it, or { error } with what the
    // script printed instead, or that it gave no answer (it didn't start, or died: lost, what it did isn't known)
    function python(script, args, done, input) {
        proc.createObject(nm, { command: ["python3", script].concat(args), input: input ?? null,
                                done: t => { if (done) done(answer(t, script)) } })
    }
    function answer(t, script) {
        try { return JSON.parse(t) } catch (e) { return { error: t.trim() || "No answer from " + script.replace(/^.*\//, ""), lost: true } }
    }

    // Moves messages to a folder of their account (lib/move.py), e.g. "Trash". which: a query, or a list of ids, which
    // goes on stdin as it may be thousands (one argument holds some 1500 of them, #5834)
    readonly property string mover: composer.replace(/compose\.py$/, "move.py")
    // from: the folders the files may move from ("account/INBOX"); a message's files elsewhere stay
    function move(folder, which, from, done) {
        if (Array.isArray(which)) python(mover, ["--ids", folder].concat(from), done, JSON.stringify(which))
        else python(mover, [folder, which].concat(from), done)
    }

    // Deletes a query's messages in Trash (or folder: "Spam") for good (lib/erase.py); done gets { erased } or { error }.
    readonly property string eraser: composer.replace(/compose\.py$/, "erase.py")
    function erase(query, from, done, folder) { python(eraser, ["--folder", folder || "Trash", query].concat(from), done) }

    // An attachment of a message being read (lib/parts.py): "open" copies it where it can be opened from, "save" to
    // the downloads folder, or to dir when given (never over a file there: "name (2).pdf"). done gets { path } or { error }.
    readonly property string parter: composer.replace(/compose\.py$/, "parts.py")
    function part(cmd, msgid, part, name, done, dir) {
        python(parter, [cmd].concat(dir ? ["--to", dir] : [], [msgid, String(part), name]), done)
    }

    // The message's HTML as a page for the browser, with nothing in it that loads from the network; done gets
    // { path } or { error }.
    function page(msgid, done) { python(parter, ["html", msgid], done) }

    // All of a message's attachments ({ part, name }) to the downloads folder, or dir; done gets { paths } or { error }.
    function saveAll(msgid, files, done, dir) {
        const pairs = files.reduce((a, f) => a.concat([String(f.part), f.name]), [])
        python(parter, ["save-all"].concat(dir ? ["--to", dir] : [], [msgid], pairs), done)
    }

    // What is over a day old in the attachments' cache (parts.py prune), but keep: the paths a message being written
    // attaches (the outbox's jobs it finds itself)
    function pruneParts(keep) { python(parter, ["prune"].concat(keep || [])) }

    // Show in folder: the folder the saved files are in, with them picked, in the file manager (parts.py show)
    function showSaved(paths) { proc.createObject(nm, { command: ["python3", parter, "show"].concat(paths), done: t => {} }) }

    // Files to attach, from the desktop's file picker; done gets their paths (none when cancelled).
    function pick(done) {
        proc.createObject(nm, { command: ["zenity", "--file-selection", "--multiple", "--separator=\n", "--title=Attach files"],
                                done: t => done(t.split("\n").filter(p => p !== "")) })
    }

    // A folder to save in (Save to…), from the desktop's file picker, starting in start; done gets its path, or "" when
    // cancelled. The trailing slash opens the picker inside start rather than at it in its parent (Disk Usage's too).
    function pickDir(start, done) {
        proc.createObject(nm, { command: ["zenity", "--file-selection", "--directory", "--title=Save to",
                                          "--filename=" + start.replace(/\/?$/, "/")],
                                done: t => done(t.trim()) })
    }

    // Everyone in the mail, for completing To and Cc: { name, address, nameAddr }, the most written with first.
    function addresses(done) {
        run(["address", "--format=json", "--output=sender", "--output=recipients", "--output=count", "--deduplicate=address", "*"], t => {
            let list = []
            try { list = JSON.parse(t) } catch (e) {}
            done(list.filter(a => a.address.indexOf("@") > 0)
                     .sort((a, b) => b.count - a.count)
                     .map(a => ({ name: a.name, address: a.address, nameAddr: a["name-addr"] })))
        })
    }

    // A message's id as a query, quoted as notmuch's syntax wants: a sender's Message-ID can hold " and words such as
    // OR, and unquoted <x"OR-tag:"inbox"OR-id:"y@z> found the whole inbox, so marking it read, replied or undoing a
    // move reached every message there (#4712). Every id put in a query goes through it.
    function idQuery(id) { return "id:\"" + String(id).replace(/"/g, "\"\"") + "\"" }

    // done(ok): whether notmuch took them (it prints nothing itself, and a Process gives only its output here)
    function tag(changes, query, done) {
        proc.createObject(nm, { command: ["sh", "-c", "notmuch tag \"$@\" && echo ok", "tag"].concat(changes, ["--", query]),
                                done: t => { if (done) done(t.trim() === "ok") } })
    }
    // The same for messages by their ids, however many: notmuch reads them on stdin, 200 a line, as one argument holds
    // only some 1500 (#5834). changes: tags of Mail's own, which need no encoding there. and: more of the query, for
    // each line ("and not …"). A line end in an id would begin a line of its own (notmuch keeps none in one)
    function tagIds(changes, ids, done, and) {
        const lines = []
        for (let i = 0; i < ids.length; i += 200) {
            const some = ids.slice(i, i + 200).map(x => idQuery(x).replace(/[\r\n]/g, " ")).join(" or ")
            lines.push(changes.join(" ") + " -- (" + some + ")" + (and ? " " + and : "") + "\n")
        }
        proc.createObject(nm, { command: ["sh", "-c", "notmuch tag --batch && echo ok"], input: lines.join(""),
                                done: t => { if (done) done(t.trim() === "ok") } })
    }

    // notmuch nests a thread as [[message, [replies]]]; walk it in the tree's order (show() then sorts it by date).
    // parent: the message a reply answers (its In-Reply-To), for twins.js
    function flatten(node, out, parent) {
        if (!Array.isArray(node)) return
        for (const n of node) {
            if (Array.isArray(n) && n.length === 2 && n[0] && n[0].headers) {
                out.push(message(n[0], parent || ""))
                flatten(n[1], out, n[0].id)
            } else {
                flatten(n, out, parent)
            }
        }
    }

    function message(m, parent) {
        const parts = collect(m.body || [])
        const file = Array.isArray(m.filename) ? m.filename[0] : m.filename
        const flowable = parts.plain !== "" && !parts.joined && !!file && Flowed.maybe(parts.plain)
        const body = Blanks.tidy(parts.plain !== "" ? plainText(parts.plain) : htmlToText(parts.html))
        const rawCut = parts.html !== "" ? Quotes.cutHtml(parts.html, Html.text) : null
        const htmlCut = rawCut ? { own: safeHtml(rawCut.own), quote: safeHtml(rawCut.quote) } : null
        return {
            id: m.id,
            from: m.headers.From || "",
            to: m.headers.To || "",
            // Who else it went to (Recipients.qml); Bcc only where the copy kept it, as a sent message's may
            cc: m.headers.Cc || "",
            bcc: m.headers.Bcc || "",
            subject: oneLine(m.headers.Subject),
            timestamp: m.timestamp,
            tags: m.tags || [],
            parent: parent || "",
            draft: (m.filename || []).some(f => /\/Drafts\/(cur|new)\//.test(f)),
            sent: (m.filename || []).some(f => /\/Sent\/(cur|new)\//.test(f)),
            gone: Order.deletedDraft(m.tags, m.filename),   // for order(), which leaves it out and takes this off
            // Blank lines tidied for reading (blanks.js): a newsletter's runs of empty and NBSP lines become one
            body: body,
            // Cleaned here, so no other file ever has the sender's own HTML (#4712). A cut one is shown by its halves:
            // cleaning the whole besides took as long again (~0.25 ms a kB)
            html: htmlCut ? htmlCut.own + htmlCut.quote : safeHtml(parts.html),
            // The quoted history (quotes.js, #5359), folded in the read view: { own, quote } of the text, and of the
            // HTML (cut before cleaning, as the marks are classes and ids the cleaning leaves out), or null
            textCut: parts.plain === "" && rawCut ? { own: Blanks.tidy(htmlToText(rawCut.own)), quote: Blanks.tidy(htmlToText(rawCut.quote)) }
                                                   : Quotes.cut(body),
            htmlCut: htmlCut,
            files: parts.files,     // attachments: { part, name, size } (size in bytes, or -1)
            invite: parts.invite,   // a calendar invitation in it: Invitation.qml reads it by Calendar
            file: file || "",       // for what notmuch's JSON leaves out (flowed.py, unsubscribe.py)
            // For unflow() only, which takes them off: the raw text, when it may be format=flowed
            flowable: flowable,
            plain: flowable ? parts.plain : undefined
        }
    }

    // The text the sender meant to be read, every piece of it in order, a message forwarded as an attachment with
    // its headers, and the attachments (parts.js)
    function collect(list) { return Parts.collect(list, Html.text) }

    // HTML for Qt's rich text with nothing in it that loads from the sender's server (html.js): as sent, for the paper
    // page, and darkened, with the sender's colours left out and links in link, for the dark one
    function safeHtml(h) { return Html.clean(h, "") }
    function darken(h, link) { return Html.clean(h, link) }
    // Enough to read an HTML-only message as text; a real renderer comes later.
    function htmlToText(h) { return Html.text(h) }
    // Some senders put HTML's entities in the plain part too ("Hei&nbsp;Jari", "viel&auml;"). One that only HTML writes
    // (&nbsp;, a letter, a numbered character) shows the part came out of HTML, and then the entities are read; a plain
    // text that only has &amp; or &lt; may be quoting HTML on purpose, so it stays as it is.
    function plainText(t) {
        if (!/&(nbsp|[a-z]+(uml|acute|grave|ring|circ|tilde|cedil|slash)|#x?[0-9a-f]+);/i.test(t)) return t
        return t.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+\d*);/gi, (m, e) => entity(e) ?? m)
    }
    function entity(e) { return Html.entity(e) }
}

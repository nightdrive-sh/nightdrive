.pragma library

// The rows of a project's Actions menu (#5013), from its actions as `tasks action --json` gives them. Pure, so
// lib/action_rows_test.py runs it in node.

// How one stands: { running, asks, failed, news, text }. A Claude action runs as a session on a task does, which the
// window follows by itself: live ({running, asks}) is that task's state, null without one. starting: just picked.
// when(stamp): a time in the user's words
function stand(a, live, starting, when) {
    const claude = a.kind === "claude", last = a.last
    const asks = claude && !!(live && live.asks)
    const running = !asks && (!!starting || (claude ? !!(live && live.running) : !!a.running))
    const at = last ? when(last.ended || last.at || "") : ""
    const failed = !running && !asks && !claude && !!last && last.ok === false
    const fresh = running || failed ? [] : a.new || []
    const on = claude && a.number ? "#" + a.number : ""
    const text = asks ? "asks you, " + on
               : running ? [on, "running" + (a.running && !claude ? " since " + when(a.running.at) : "")].filter(x => x).join(", ")
               : failed ? (last.lost ? "cut off" : "failed (exit " + last.code + ")") + (at ? ", " + at : "")
               : fresh.length ? fresh.length + " new" + (fresh.length <= 3 ? ": " + fresh.map(t => "#" + t.number).join(", ") : "")
               : !last ? (a.confirm ? "asks first" : "")
               : claude ? [on, at].filter(x => x).join(", ")
               : at ? "ok, " + at : "ok"
    return { running: running, asks: asks, failed: failed, news: fresh.length > 0, text: text }
}

// In the menu's order: those of no group first (under a heading they would look like its own), then each group as a
// section where its first action is
function ordered(actions) {
    const groups = [""]
    for (const a of actions) if (groups.indexOf(a.group || "") < 0) groups.push(a.group)
    return groups.reduce((out, g) => out.concat(actions.filter(a => (a.group || "") === g)), [])
}

const GLYPHS = { command: "play", claude: "bot", build: "rocket" }

// of(a): stand() of it; known(icon): whether the font has it; colors: {danger, primary}. After the actions: New action…,
// always there, so the menu is never empty
function rows(actions, of, known, colors) {
    const out = []
    for (const a of ordered(actions)) {
        const s = of(a)
        out.push({ text: a.name, act: "run", id: a.id, action: a, detail: s.text, section: a.group || "",
                   busy: s.running, glyph: s.failed ? "triangle-alert" : s.asks ? "message-circle-question"
                                         : a.icon && known(a.icon) ? a.icon : GLYPHS[a.kind] || "play",
                   tint: s.failed ? colors.danger : s.running || s.asks || s.news ? colors.primary : "" })
        // What it printed stays in reach after a good run too: it may be what it was run for (#5050)
        if ((s.running || s.failed || a.printed) && a.log)
            out.push({ text: a.name + ": output", act: "log", id: a.id, action: a, section: a.group || "", glyph: "file-text" })
    }
    // Under a group, a section of a blank name: a gap, so these don't look like the group's. None without groups
    const gap = out.length && out[out.length - 1].section ? " " : ""
    out.push({ text: "New action…", act: "new", id: "", section: gap, glyph: "plus", note: "Plan it with Claude: a build, a deploy, a script" })
    if (actions.length) out.push({ text: "Edit or remove…", act: "edit", id: "", section: gap, glyph: "pencil" })
    return out
}

// What a run of it is, for `tasks action --run --shown` to check it still is so (action_cli.facts' names). The folder
// only when it has one: without, the user is asked for it and the run goes on
function shown(a) {
    const out = a.kind === "claude" ? { "Tells Claude": a.instruction } : { Runs: a.command }
    if (a.dir) out.In = a.dir
    return JSON.stringify(out)
}

// The options `tasks action --edit` takes for what the form changed: only that, so what Claude or another window
// changed meanwhile isn't put back. "=": a value that starts with "-" is no option to argparse
function edits(a, form) {
    const out = [], word = { name: "--name=", command: "--cmd=", instruction: "--ask=", group: "--group=", own_dir: "--dir=" }
    for (const k in word) if (form[k] !== undefined && form[k] !== (a[k] || "")) out.push(word[k] + form[k])
    for (const k of ["confirm", "terminal", "show_result"])
        if (form[k] !== undefined && form[k] !== !!a[k]) out.push((form[k] ? "--" : "--no-") + k.replace("_", "-"))
    return out
}

// How its last run went, for the result panel (#5050), from `tasks action --log`'s row. when(stamp): a time in words
function went(a, when) {
    if (a.running) return "Running since " + when(a.running.at)
    const last = a.last
    if (!last) return "Not run yet"
    const end = last.ended || last.at || "", s = last.ended ? Math.round((new Date(last.ended) - new Date(last.at)) / 1000) : 0
    const took = !(s > 0) ? "" : ", took " + (s < 60 ? s + " s" : s < 3600 ? Math.floor(s / 60) + " min" + (s % 60 ? " " + s % 60 + " s" : "")
                                              : Math.floor(s / 3600) + " h " + Math.floor(s % 3600 / 60) + " min")
    return (last.lost ? "Cut off" : last.ok ? "Done" : "Failed (exit " + last.code + ")") + (end ? " · " + when(end) : "") + took
}

// What the window does as an action ends (#5050): "panel" opens its output, "toast" says it ended, "" leaves it to the
// notification. e: {show, printed} from action_end.py; w: {visible, front: the user is in it, here: started from it,
// busy: something is being written or open over the window, follows: the panel shows this very action}
function atEnd(e, w) {
    if (!w.visible) return ""
    if (w.follows) return "follows"
    if (w.here && e.show && e.printed && !w.busy) return "panel"
    return w.front ? "toast" : ""
}

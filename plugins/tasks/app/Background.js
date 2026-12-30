.pragma library

// Companion's page has this file too, as Status.js (config/companion/lib/sharedjs.py): plain JavaScript, no QML.
// What a task's Claude runs in the background, in words (#6345). st.background: [{agent, text, at}] of runs.state
// (lib/background_work.py, which also says whether Claude goes on by itself once it ends).

function works(st) { return st && st.background || [] }

// "an agent", "2 commands", "an agent and 2 commands"; one: the word for a single one ("a" for "Waiting for a
// command", "1" for a count)
function counted(st, one) {
    const agents = works(st).filter(w => w.agent).length, commands = works(st).length - agents
    const words = (n, name, article) => n === 1 ? (one === "1" ? "1" : article) + " " + name : n + " " + name + "s"
    return [agents ? words(agents, "agent", "an") : "", commands ? words(commands, "command", "a") : ""].filter(x => x).join(" and ")
}

// Since when it waits, for the row's duration: the longest-running agent, else the youngest command, whose age is what
// brings the task back to Needs you
function since(st) {
    const agents = works(st).filter(w => w.agent && w.at).map(w => w.at), commands = works(st).map(w => w.at || 0)
    return agents.length ? Math.min.apply(null, agents) : commands.length ? Math.max.apply(null, commands) : 0
}

// The state's words with what runs beside it ("Your turn · 1 command in the background"); a waiting one says it itself
function beside(st, base) {
    if (!works(st).length || st.kind === "background" && base) return base
    return (base ? base + " · " : "") + counted(st, "1") + " in the background"
}

.pragma library
// Running a channel behind clicks (#5205): the commands (#5192) are hard for a casual user, so what an operator does
// is in a name's menu (operator, voice, remove) and in the channel's details (its topic, whether searches show it, an
// invite). Each click becomes the same line a user could type, which chatd reads as it reads a typed one
// (backend/commands.py), so there is one way to send it. Pure: rows, lines and the demo's make-believe, tested in node
// (running_test.py).

// A name's menu after Message and Mention: only what one may do there. meOp: one is the channel's operator; them:
// { nick, op, voice } as IrcChat's people() has them (null: not in the channel). An op's mark isn't voice: both shown
function personRows(meOp, them) {
    // Not on one's own row: Remove operator there is one click that may not be won back
    if (!meOp || !them || them.self) return []
    return [
        { text: them.op ? "Remove operator" : "Make operator", glyph: them.op ? "shield-off" : "shield",
          act: them.op ? "deop" : "op", line: true },
        { text: them.voice ? "Take voice" : "Give voice", glyph: them.voice ? "mic-off" : "mic",
          act: them.voice ? "devoice" : "voice" },
        { text: "Remove from the channel…", glyph: "user-x", act: "kick" }
    ]
}

// One line, whatever was pasted: a line break would end the IRC line and begin another command
function oneLine(text) { return (text || "").replace(/[\r\n\0]+/g, " ").trim() }

// The line a row sends in the channel (a name for the person's rows, value for a reason, a topic, an invite's name).
// The topic names its channel: a topic beginning with # would be read as one. An empty one is cleared, which /topic
// can't say (without words it asks the topic)
function command(act, channel, nick, value) {
    const v = oneLine(value)
    switch (act) {
    case "op": return "/op " + nick
    case "deop": return "/deop " + nick
    case "voice": return "/voice " + nick
    case "devoice": return "/devoice " + nick
    case "kick": return "/kick " + nick + (v ? " " + v : "")
    case "topic": return v ? "/topic " + channel + " " + v : "/quote TOPIC " + channel + " :"
    case "visible": return "/mode " + channel + " -s"
    case "hidden": return "/mode " + channel + " +s"
    // One name: a second word would be read as the channel (/invite name #channel)
    case "invite": return v && !/\s/.test(v) ? "/invite " + v + " " + channel : ""
    }
    return ""
}

// Who may set the topic: an operator, or anyone where the channel isn't +t. Modes unknown yet ("" before its 324
// comes) read as +t, as nearly every channel is: an Edit topic the server refuses is worse than one that comes late
function canTopic(meOp, modes) { return meOp || (modes !== undefined && modes !== null && modes !== "" && modes.indexOf("t") < 0) }
// +s hides a channel from LIST, so from Find a channel too
function visible(modes) { return (modes || "").indexOf("s") < 0 }

// /help and /? open the key sheet, where the commands are (a lone ? is a message: someone asking)
function isHelp(text) { return /^\/(help|\?)\s*$/i.test((text || "").trim()) }

// The demo has no server: a line a row sends is done to its made-up channel, as the server would, and said there.
// ch: { ops, voices, names, modes, topic }, each a copy → the same with the change, and note: the line shown
function demo(ch, line, me) {
    const out = { ops: ch.ops.slice(), voices: ch.voices.slice(), names: ch.names.slice(), modes: ch.modes || "",
                  topic: ch.topic || "", note: "" }
    const m = /^\/(\w+)\s*(.*)$/.exec(line)
    if (!m) return out
    const word = m[1], rest = m[2], args = rest.split(/\s+/)
    const drop = (list, n) => list.filter(x => x !== n)
    if (word === "op" || word === "deop" || word === "voice" || word === "devoice") {
        const key = word.indexOf("op") >= 0 ? "ops" : "voices", on = word.indexOf("de") !== 0
        out[key] = on ? drop(out[key], args[0]).concat([args[0]]) : drop(out[key], args[0])
        out.note = me + " sets " + (on ? "+" : "-") + (key === "ops" ? "o " : "v ") + args[0]
    } else if (word === "kick") {
        out.names = drop(out.names, args[0]); out.ops = drop(out.ops, args[0]); out.voices = drop(out.voices, args[0])
        const why = rest.slice(args[0].length).trim()
        out.note = me + " removed " + args[0] + (why ? ": " + why : "")
    } else if (word === "topic" || word === "quote") {
        out.topic = word === "topic" ? rest.slice(args[0].length).trim() : ""
        out.note = me + (out.topic ? " changed the topic to: " + out.topic : " cleared the topic")
    } else if (word === "mode") {
        const s = args[1] || ""
        out.modes = s[0] === "+" ? (out.modes.replace(/s/g, "") + "s").split("").sort().join("") : out.modes.replace(/s/g, "")
        out.note = me + " sets " + s
    } else if (word === "invite") {
        out.note = "Invited " + args[0]
    }
    return out
}

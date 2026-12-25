.pragma library
// What Chat never writes to the disk of what is typed and not sent (#5964, ChatDrafts): a line that looks like it gives
// a password (/msg NickServ identify …, /oper, /pass, a channel's key), and all that is typed to a network's services.
// It would rather leave a draft without one than keep one with: a slip counts too (no /, a misspelt NickServ). Pure:
// tested in node (secret_test.py).

// A message that begins so, with at most three words after, is a service's password command, whoever it is written to
const GIVES = /^:?(s?identify|auth|authenticate|login|register|ghost|regain|recover|(set\s+)?(password|passwd|pass)|setpass|resetpass)(\s+\S+){0,3}$/i
const TELLS = ["msg", "query", "privmsg", "notice", "squery"]        // each takes a name first
const COMMANDS = ["oper", "pass", "authenticate", "auth", "identify", "id", "login", "register", "sasl", "ghost", "regain", "recover",
                  "release", "ns", "cs", "os", "ms"]

// NickServ and the others' names, QuakeNet's Q, Undernet's X, and any address with a server (Q@CServe.quakenet.org)
function service(name) {
    const n = (name || "").replace(/^[:@]+/, "").replace(/[:,]+$/, "")
    return /serv$/i.test(n) || /^[qx]$/i.test(n) || n.indexOf("@") > 0
}

function lineGives(line) {
    const m = /^(\/*)\s*@?([^\s:,]+)[:,]?(?:\s+([\s\S]*))?$/.exec(line.trim())
    if (!m) return false
    const slash = m[1] !== "", word = m[2].toLowerCase(), rest = (m[3] || "").trim()
    if (TELLS.indexOf(word) >= 0 || slash && (word === "q" || word === "m")) {
        const to = rest.split(/\s+/)[0], body = rest.slice(to.length).trim()
        return service(to) || slash && GIVES.test(body)
    }
    if (/serv$/.test(word)) return slash || GIVES.test(rest)            // /nickserv …, "NickServ: identify …"
    if (!slash) return word === "identify" && /^\S+(\s+\S+)?$/.test(rest)     // the / forgotten
    if (word === "quote" || word === "raw") return lineGives("/" + rest.replace(/^[/:]+/, ""))
    if (word === "join" || word === "j") return /^\S+\s+\S/.test(rest)        // #channel key
    if (word === "mode") return /(^|\s)\S*\+[a-z]*k/i.test(rest)
    return COMMANDS.indexOf(word) >= 0
}

// text as typed in the conversation with target (a channel or a person)
function gives(text, target) {
    if (!/^[#&]/.test(target || "") && service(target)) return true
    const t = text || ""
    return lineGives(t) || t.split(/[\r\n]+/).some(lineGives)      // whole too: the command's word may be a line of its own
}

.pragma library

// A bare web address in Claude's reply ("phoronix.com", "news.itsfoss.com/linux") as a link to its https:// page
// (#5398): Claude names sites that way more often than with a whole https:// address, and they read as plain text.
// A pass over the HTML Markdown.js made (Ask Claude's answers, kit's ClaudeReply), not part of html() itself, so a
// note's text stays as written.
// A file's name must not become one: config.lua, README.md, install.sh, Xcode.app. So the name has to end in a
// domain of the web's (TLDS), and those that are also common file extensions (.md .py .sh .rs .so .pl .zip .app …)
// are left out on purpose; a version (1.2.3) ends in no letters. Not inside a link already made (an address or a
// [label](url)), nor in code; not after "@" (a mail address) or "/" (a path), nor before another ".word" (foo.com.py).
const TLDS = "com|net|org|io|dev|ai|co|me|tv|fm|gg|info|news|blog|tech|xyz|site|online|social|edu|gov|eu|fi|se|no|dk|"
           + "ee|de|nl|be|fr|ch|at|es|pt|ie|cz|uk|us|ca|au|nz|jp|kr|cn|ru|br|mx"
const LABEL = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
const DOMAIN = new RegExp(`(^|[\\s(\\[])((?:${LABEL}\\.)+(?:${TLDS}))(?![\\w-]|\\.[\\w-])(\\/[^\\s<]*[^\\s<.,;:!?)])?`, "gi")

// c is the look: its primary colours the link, as Markdown.js colours its own
function links(rich, c) {
    let inA = 0, inCode = 0
    return rich.split(/(<[^>]*>)/).map((part, i) => {
        if (i % 2) {
            const tag = /^<(\/?)(a|code|pre)[\s>]/i.exec(part)
            if (tag) {
                const step = tag[1] ? -1 : 1
                if (tag[2].toLowerCase() === "a") inA = Math.max(0, inA + step)
                else inCode = Math.max(0, inCode + step)
            }
            return part
        }
        if (inA || inCode) return part
        return part.replace(DOMAIN, (m, before, host, path) =>
            `${before}<a href="https://${host}${path || ""}" style="color:${c.primary}; text-decoration:none">${host}${path || ""}</a>`)
    }).join("")
}

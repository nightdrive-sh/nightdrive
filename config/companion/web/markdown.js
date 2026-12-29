// Web kit: Markdown (config/companion/kit/README.md)
// The Markdown Claude writes, as HTML for a session's own view (detail.js): headings, paragraphs, lists, quotes, fenced
// code, pipe tables, and inline code, bold, italic and links. Not a full CommonMark: what Claude's replies use.
// Safe by construction: every piece of text goes through esc() first, and only the tags made here are added; a link is
// one only when it is http(s), and opens outside the app; a bare address is one too (weblinks.js, #6205).
import { esc } from "./api.js";
import { copyButton } from "./copy.js";
import { linkAddresses, linkAngled, webLink } from "./weblinks.js";
// A block's text without the indent a list gave it, the desktop's own rule (#6216). Without the file (a server not
// started again since it came) the lines are as written
const CodeBlock = await import("./shared/CodeBlock.js").catch(() => null);

const FENCE = /^\s*(```|~~~)/;
const BULLET = /^(\s*)[-*+]\s+(.*)$/;
const NUMBERED = /^(\s*)\d+[.)]\s+(.*)$/;
const HEADING = /^(#{1,6})\s+(.*)$/;
// [words](https://…), the address with the brackets it has pairs of: …/Mercury_(planet)
const LINK = /\[([^\]]+)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)/g;
const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

// Bold and italic, on text already escaped
const marks = s => s
  .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
  .replace(/(^|[^\w*])\*([^*\s][^*]*)\*(?!\w)/g, "$1<i>$2</i>")
  .replace(/(^|[^\w])_([^_\s][^_]*)_(?!\w)/g, "$1<i>$2</i>");

// Inline marks on one line of text. Code spans are taken out first, so nothing inside them is touched, and links
// next, so a _ or * in an address isn't taken for italic inside its href (#4781): only their text gets the marks.
// Bare addresses come after the links made with words, whose own are placeholders by then, so none is linked twice.
function inline(text) {
  const codes = [], links = [];
  let s = text.replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
  const hold = html => `\u0001${links.push(html) - 1}\u0001`;
  s = esc(s).replace(LINK, (_, t, url) => hold(webLink(url, marks(t))));
  s = linkAddresses(linkAngled(s, hold), hold);
  s = marks(s).replace(/\u0001(\d+)\u0001/g, (_, i) => links[i]);
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${esc(codes[i])}</code>`);
}

function cells(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => inline(c.trim()));
}

function table(rows) {
  const [head, , ...body] = rows;
  return `<table><thead><tr>${cells(head).map(c => `<th>${c}</th>`).join("")}</tr></thead><tbody>` +
    body.map(r => `<tr>${cells(r).map(c => `<td>${c}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
}

// One list, its items by their own marker; a deeper indent goes into the item above it
// base: the source line of lines[0], written on each item (data-line) when given (markdown's base)
function list(lines, at, base) {
  const own = BULLET.test(lines[at]) ? BULLET : NUMBERED;    // a list of the other kind next to it is a list of its own
  const first = lines[at].match(own);
  const tag = own === BULLET ? "ul" : "ol";
  // It goes on from its first number, as on the desktop (kit/Markdown.js openItem): a code block or a paragraph between
  // two items ends the list here, and the next one began at 1 again (#6217)
  const n = tag === "ol" ? parseInt(lines[at].trim(), 10) : 1;
  const start = n === 1 ? "" : ` start="${n}"`;
  const indent = first[1].length;
  const items = [];
  let i = at;
  while (i < lines.length) {
    const m = lines[i].match(BULLET) || lines[i].match(NUMBERED);
    if (!m) break;
    if (m[1].length > indent && items.length) {
      const [html, next] = list(lines, i, base);
      items[items.length - 1].html += html;
      i = next;
      continue;
    }
    if (m[1].length < indent || !own.test(lines[i])) break;
    items.push({ html: inline(m[2]), line: i });
    i++;
  }
  return [`<${tag}${start}>${items.map(t => `<li${base === null ? "" : ` data-line="${base + t.line}"`}>${t.html}</li>`).join("")}</${tag}>`, i];
}

// A command written inline (`sudo rpm -e …`) as a fenced block of its own, so it gets its copy button: a question
// names the command you should run, and selecting it out of a sentence was the only way to copy it. The same rule as
// Tasks' card (kit/Markdown.js liftCommands, #4153): a span with a space and at least LIFT_MIN characters; a short `-e`
// or `tasks show` stays in its sentence. Not inside a fence, nor in a table row, whose cell a fence would break (#4177).
const LIFT_MIN = 20;
const isCommand = code => /\s/.test(code.trim()) && code.trim().length >= LIFT_MIN;
export function liftCommands(md) {
  let fenced = false;
  return String(md ?? "").replace(/\r\n?/g, "\n").split("\n").map(line => {
    if (FENCE.test(line)) { fenced = !fenced; return line; }
    if (fenced || /^\s*\|/.test(line)) return line;
    // the sentence's mark right after a lifted command goes with it: a "." or "?" alone under the block read as a stray
    return line.replace(/`([^`\n]+)`([.,;:!?]*)/g, (all, code) =>
      isCommand(code) ? "\n```\n" + code.trim() + "\n```\n" : all);
  }).join("\n");
}

// The command a line is, alone on it (with at most a sentence's mark after it), "" when it is none: a block everywhere,
// not in a question only (#6031; kit/Markdown.js liftLines). One inside a sentence stays there: a reply is prose, and
// lifting each would cut it up
function commandLine(line) {
  const code = line.match(/^\s*`([^`]+)`[.,;:!?]*\s*$/)?.[1] || "";
  return isCommand(code) ? code.trim() : "";
}

// A code block with its copy button. cls "cmd": a command, whose long line wraps
export const codeBlock = (code, cls = "") =>
  `<div class="pre${cls && " " + cls}"><pre><code>${esc(code)}</code></pre>${copyButton()}</div>`;

// base: for a note whose boxes are ticked (notebox.js), the line its text starts at in the source: each list item then
// says which line it is of, so nothing else has to find it again
export function markdown(text, base = null) {
  const lines = String(text ?? "").replace(/\r/g, "").split("\n");
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (FENCE.test(line)) {
      const close = line.trim().slice(0, 3);
      const code = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(close); i++) code.push(lines[i]);
      i++;
      out.push(codeBlock(CodeBlock ? CodeBlock.text(line, code) : code.join("\n")));
      continue;
    }
    const h = line.match(HEADING);
    if (h) { out.push(`<h${Math.min(h[1].length + 2, 6)}>${inline(h[2])}</h${Math.min(h[1].length + 2, 6)}>`); i++; continue; }
    if (line.includes("|") && TABLE_RULE.test(lines[i + 1] || "")) {
      const rows = [];
      for (; i < lines.length && lines[i].includes("|"); i++) rows.push(lines[i]);
      out.push(table(rows));
      continue;
    }
    if (BULLET.test(line) || NUMBERED.test(line)) {
      const [html, next] = list(lines, i, base);
      out.push(html);
      i = next;
      continue;
    }
    if (/^\s*>/.test(line)) {
      const quote = [], from = base === null ? null : base + i;
      for (; i < lines.length && /^\s*>/.test(lines[i]); i++) quote.push(lines[i].replace(/^\s*>\s?/, ""));
      out.push(`<blockquote>${markdown(quote.join("\n"), from)}</blockquote>`);
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.push("<hr>"); i++; continue; }
    // A paragraph: lines until a blank one or another block; a single line break stays one
    let para = [];
    const flush = () => { if (para.length) out.push(`<p>${para.join("<br>")}</p>`); para = []; };
    for (; i < lines.length && lines[i].trim() && !FENCE.test(lines[i]) && !HEADING.test(lines[i]) &&
           !BULLET.test(lines[i]) && !NUMBERED.test(lines[i]) && !/^\s*>/.test(lines[i]); i++) {
      const command = commandLine(lines[i]);
      if (command) { flush(); out.push(codeBlock(command, "cmd")); } else para.push(inline(lines[i]));
    }
    flush();
  }
  return out.join("");
}

// A bare web address in text as a link (#6205): "https://…" written as it is, as Claude lists its sources. Used by
// Claude's Markdown (markdown.js), your own words in a conversation (threadline.js) and a podcast's plain text
// (podcastpages.js), so an address ends at the same place in each. Only http and https; it opens outside the app.
// All of it works on text esc() has been through: an address holds & as &amp; (and ' as &#39;), while &lt; &gt; and
// &quot; end it, as a space does. So do the control characters other passes leave as placeholders for their own HTML.
const PART = "(?:&amp;|&#39;|[^\\s<>\"&\\u0000-\\u001f])";
const ADDRESS = `https?:\\/\\/(?=[a-z0-9\\[])${PART}+`;
const BARE = new RegExp(`(^|[^a-z0-9])(${ADDRESS})`, "gi");      // not the end of another word or scheme
const ANGLED = new RegExp(`&lt;(${ADDRESS})&gt;`, "gi");

// The link; words: its text as HTML, the address itself without them
export const webLink = (url, words = url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${words}</a>`;

const count = (s, c) => s.split(c).length - 1;

// Where the address ends: a sentence's mark after it isn't its own, nor a bracket it didn't open ("(see https://…)"),
// while one it did is (Wikipedia's Mercury_(planet)). A * _ or ~ at its end closes the text's bold or italic, unless
// the address has the same mark earlier (https://…/_name_) and none stands right before it (before)
function ownEnd(url, before) {
  for (;;) {
    const end = url.match(/(?:&#39;|[.,:!?'’”»…]|([*_~])\1*|[)\]])$/)?.[0] || (/&amp;$/.test(url) ? "" : url.match(/;$/)?.[0]);
    if (!end) return url;
    const rest = url.slice(0, -end.length);
    if (end === ")" && count(url, "(") >= count(url, ")")) return url;
    if (end === "]" && count(url, "[") >= count(url, "]")) return url;
    if (/^[*_~]/.test(end) && rest.includes(end[0]) && before !== end[0]) return url;
    url = rest;
  }
}

// text's addresses as links; hold: what stands in for each link's HTML (markdown.js's placeholders)
export function linkAddresses(text, hold = html => html) {
  return text.replace(BARE, (_, before, all) => {
    const url = ownEnd(all, before);
    return before + hold(webLink(url)) + all.slice(url.length);
  });
}

// Markdown's <https://…>: the address between the brackets whole, and they go
export const linkAngled = (text, hold) => text.replace(ANGLED, (_, url) => hold(webLink(url)));

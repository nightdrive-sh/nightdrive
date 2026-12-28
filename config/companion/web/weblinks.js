// A bare web address in text as a link (#6205): "https://…" written as it is, as Claude lists its sources. Used by
// Claude's Markdown (markdown.js), your own words in a conversation (threadline.js) and a podcast's plain text
// (podcastpages.js), so an address ends at the same place in each, and on the desktop: where it does is the desktop's
// own rule (shared/WebAddress.js, #6206). It opens outside the app. All of it works on text esc() has been through.
const Address = await import("./shared/WebAddress.js").catch(() => null);

// The link; words: its text as HTML, the address itself without them
export const webLink = (url, words = url) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${words}</a>`;

// text's addresses as links; hold: what stands in for each link's HTML (markdown.js's placeholders)
export function linkAddresses(text, hold = html => html) {
  if (!Address) return text;
  return Address.split(text, true).map((part, i) => i % 2 ? hold(webLink(part)) : part).join("");
}

// Markdown's <https://…>: the address between the brackets whole, and they go
export const linkAngled = (text, hold) => Address ? text.replace(Address.ANGLED_ESCAPED, (_, url) => hold(webLink(url))) : text;

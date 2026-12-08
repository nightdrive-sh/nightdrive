// A note as HTML for the Notes view (#4074): its Markdown (markdown.js) under the title the pane shows, so without its
// heading line; its task boxes as buttons to tick (notebox.js), its
// #tags as buttons that pick the tag (data-tag; tags.py's pattern: not in code or a link), and its pictures, which are
// files beside it in the notes (`![](plan.png)`, relative to its folder), from /api/notes/file. A picture elsewhere on
// the web isn't loaded (the page's Content-Security-Policy): its words stand in.
import { esc } from "./api.js";
import { markdown } from "./markdown.js";
import { boxed } from "./notebox.js";
import { fileUrl } from "./notedata.js";

const L = "A-Za-zÀ-ÖØ-öø-ɏͰ-ϿЀ-ӿ";
const TAG = new RegExp(`(^|[\\s(\\[])#([${L}][${L}0-9_/-]*[${L}0-9_]|[${L}])`, "g");
// On one line: a match over a line break would move the boxes' lines after it
const PICTURE = /!\[([^\]\n]*)\]\(<?([^)\s>]+)>?(?:[ \t]+"[^"\n]*")?\)/g;
const HEADING = /^#{1,6}[ \t]+.*$/;

// The text after its heading line (rename.py split_head): what the pane shows under the title
export function body(text) {
  const lines = String(text || "").split("\n");
  const i = lines.findIndex(l => l.trim());
  return i >= 0 && HEADING.test(lines[i].replace(/\r$/, "")) ? lines.slice(i + 1).join("\n") : String(text || "");
}

// A picture's link as a path in the notes: relative to the note's folder, %20 and the like decoded, ".." taken back
export function picturePath(folder, link) {
  let path;
  try { path = decodeURIComponent(link); } catch { path = link; }
  const out = folder ? folder.split("/") : [];
  for (const part of path.split("/")) {
    if (part === "..") out.pop();
    else if (part && part !== ".") out.push(part);
  }
  return out.join("/");
}

export function noteHtml(text, folder) {
  const pics = [];
  const src = body(text).replace(PICTURE, (_, alt, link) => {
    if (/^[a-z]+:/i.test(link)) return alt || link;
    return `\u0002${pics.push({ alt, path: picturePath(folder, link) }) - 1}\u0002`;
  });
  // A box says its line in the whole text, heading and all
  const head = String(text || "").split("\n").length - body(text).split("\n").length;
  let html = boxed(markdown(src, head));
  let skip = 0;
  html = html.split(/(<[^>]+>)/).map(part => {
    if (part.startsWith("<")) {
      if (/^<(a|code|pre)\b/.test(part)) skip++;
      else if (/^<\/(a|code|pre)>/.test(part)) skip = Math.max(0, skip - 1);
      return part;
    }
    if (skip) return part;
    return part.replace(TAG, (_, lead, tag) => `${lead}<button class="ntag" data-tag="${tag}">#${tag}</button>`);
  }).join("");
  return html.replace(/\u0002(\d+)\u0002/g, (_, i) => {
    const p = pics[i];
    return `<img class="npic" src="${esc(fileUrl(p.path))}" alt="${esc(p.alt)}" loading="lazy">`;
  });
}

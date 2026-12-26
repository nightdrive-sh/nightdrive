// The desktop's icons by name (#4198): the lucide font with the windows' lighter stroke (Icons.familyLight), served
// as fonts/lucide, and Icons.qml's code points, shared as they are (shared/glyphs.js, lib/sharedjs.py). So a project's
// icon picked on the desktop (any of look.py's) draws here as there, with no SVG to add for it.
// A page without them (a copy of Companion without the repo beside it) draws nothing in their place.
const shared = await import("./shared/glyphs.js").catch(() => null);
const glyphs = shared?.glyphs || {};

// <i class="g …">, sized by the font's size where it sits (CSS), tinted by its colour
export function glyph(name, cls = "", style = "") {
  const code = glyphs[name];
  return code ? `<i class="g${cls ? " " + cls : ""}"${style ? ` style="${style}"` : ""} aria-hidden="true">${String.fromCodePoint(code)}</i>` : "";
}
// The icon as a character of the font, for what draws it itself (the map's marks)
export const glyphText = name => glyphs[name] ? String.fromCodePoint(glyphs[name]) : "";

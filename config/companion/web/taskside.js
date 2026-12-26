// The Tasks view's sidebar as the desktop window's (Sidebar.qml, #4198): Needs you, Running, Today and Upcoming, the
// projects under their heading with their own icons and colours (the pinned first, the rest folded under More when
// there are many, the archived ones behind one quiet row, #5910), Done at the foot. Its rows and counts are Status.sources'.
// The sidebar itself is the apps' frame (appframe.js); narrow, its rows are the view's first page (tasks.js, #6030).
import { esc } from "./api.js";
import { glyph } from "./glyph.js";

// Archived's data-view: a project called Archived has the id "archived", and no list's folder starts with a dot. Status.KEEP_ARCHIVED too
export const ARCHIVED = ".archived";

// Archived's page: its projects, a tap opens one. Bringing one back is the desktop's, as every change to a project
export function archivedHtml(rows) {
  return rows.map(l => `<button class="af-row tk-view" data-view="${esc(l.id)}">
    ${glyph(l.glyph, "", l.tint ? `color:${l.tint}` : "")}<span>${esc(l.name)}</span><b>${l.count || ""}</b></button>`).join("");
}

// The sidebar's rows; view: the one shown ({kind, id}); fold: More's {open, keep}
export function sideHtml(sources, view) {
  const out = [];
  let projects = false, foot = false;
  for (const s of sources) {
    if (["list", "more", "archived"].includes(s.kind) && !projects) {
      projects = true;
      out.push(`<div class="af-sec">Projects</div>`);
    }
    if (s.kind === "more") {
      out.push(`<button class="af-sec af-more" data-more="1">More${glyph(s.open ? "chevron-down" : "chevron-right")}</button>`);
      continue;
    }
    if (s.kind === "done" && !foot) { foot = true; out.push(`<div class="af-gap"></div>`); }
    const id = s.kind === "list" ? s.id : s.kind === "archived" ? ARCHIVED : s.kind;
    const on = view.kind === s.kind && (s.kind !== "list" || view.id === s.id);
    const tint = s.kind === "list" && s.tint ? `color:${s.tint}` : "";
    out.push(`<button class="af-row tk-view${on ? " on" : ""}${s.kind === "needs" && s.count ? " needs" : ""}${s.kind === "archived" ? " quiet" : ""}" data-view="${esc(id)}">
      ${glyph(s.glyph, "", tint)}<span>${esc(s.name)}</span><b>${s.count || ""}</b></button>`);
  }
  return out.join("");
}

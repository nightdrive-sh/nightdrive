// The Tasks view's sidebar as the desktop window's (Sidebar.qml, #4198): Needs you, Running, Today and Upcoming, the
// projects under their heading with their own icons and colours (the pinned first, the rest folded under More when
// there are many), Done at the foot. Its rows and counts are Status.sources'.
// The sidebar itself, beside the list or a drawer over it, is the apps' frame (appframe.js).
import { esc } from "./api.js";
import { glyph } from "./glyph.js";

// The sidebar's rows; view: the one shown ({kind, id}); fold: More's {open, keep}
export function sideHtml(sources, view) {
  const out = [];
  let projects = false, foot = false;
  for (const s of sources) {
    if ((s.kind === "list" || s.kind === "more") && !projects) {
      projects = true;
      out.push(`<div class="af-sec">Projects</div>`);
    }
    if (s.kind === "more") {
      out.push(`<button class="af-sec af-more" data-more="1">More${glyph(s.open ? "chevron-down" : "chevron-right")}</button>`);
      continue;
    }
    if (s.kind === "done" && !foot) { foot = true; out.push(`<div class="af-gap"></div>`); }
    const id = s.kind === "list" ? s.id : s.kind;
    const on = view.kind === s.kind && (s.kind !== "list" || view.id === s.id);
    const tint = s.kind === "list" && s.tint ? `color:${s.tint}` : "";
    out.push(`<button class="af-row tk-view${on ? " on" : ""}${s.kind === "needs" && s.count ? " needs" : ""}" data-view="${esc(id)}">
      ${glyph(s.glyph, "", tint)}<span>${esc(s.name)}</span><b>${s.count || ""}</b></button>`);
  }
  return out.join("");
}

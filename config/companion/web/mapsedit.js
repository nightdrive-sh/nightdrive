// A place saved to Favourites from the Maps view, or a saved one changed (#6020): its name and note, as the desktop's FavouritePanel. Its
// icon stays the one it has, or the place's own; another is picked on the computer.
import { esc, sheet, toast } from "./api.js";
import { glyph } from "./glyph.js";
import { remove, save } from "./mapsdata.js";

export function removeAsked(p) {
  const undo = remove(p);
  toast(`${p.name} removed`, false, { label: "Undo", run: undo });
}

// p: the place, or the saved one ({ saved: true }); then(): saved or removed
export function openEdit(p, then = () => {}) {
  const s = sheet(`<form class="mv-edit" action="#">
      <div class="row"><span class="sec">${p.saved ? "Edit favourite" : "Save to Favourites"}</span></div>
      <input type="text" name="name" maxlength="200" aria-label="Name" placeholder="Name" autocomplete="off" enterkeyhint="done" value="${esc(p.name)}">
      <textarea name="note" rows="3" maxlength="20000" aria-label="Note" placeholder="Note">${esc(p.note || "")}</textarea>
      <div class="row">${p.saved ? `<button type="button" class="pill quiet danger" data-remove>${glyph("trash-2")}<span>Remove</span></button>` : ""}
        <span class="spacer"></span><button type="button" class="pill" data-cancel>Cancel</button><button class="pill main">Save</button></div></form>`,
    { cls: "small", hold: () => changed() });
  const form = s.el.querySelector("form"), { name, note } = form.elements;
  const changed = () => name.value !== p.name || note.value !== (p.note || "");      // a tap beside it doesn't lose what is written
  form.querySelector("[data-cancel]").onclick = s.close;
  form.querySelector("[data-remove]")?.addEventListener("click", () => { s.close(); removeAsked(p); then(); });
  form.addEventListener("submit", e => {
    e.preventDefault();
    if (!name.value.trim()) return name.focus();
    if (!p.saved || changed()) {
      const undo = save(p, { name: name.value, note: note.value });
      toast(p.saved ? "Saved" : "Saved to Favourites", false, { label: "Undo", run: undo });
    }
    s.close();
    then();
  });
}

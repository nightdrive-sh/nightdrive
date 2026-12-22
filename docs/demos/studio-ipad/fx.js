// The Effects page: the track's chain in the order the sound goes through it, a tap picks one, its switch turns it on or
// off; under it the picked one's presets and knobs. Adding, removing and the order stay in Studio.
"use strict";
const FxPage = (() => {
  const picked = {};               // each track's picked effect, the iPad's own
  const div = (cls, html) => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html || ""; return e; };
  function open(box, t) {
    const T = () => Song.byId(t.id);
    const chain = div("chain");
    if (!T().effects.length) { box.append(div("none", "No effects. Add one in Studio.")); return { lay() {}, draw() {}, touched() {} }; }
    const at = Math.min(picked[t.id] || 0, T().effects.length - 1);
    const fx = () => T().effects[at], kind = Effects.byType(fx().type);
    T().effects.forEach((f, i) => {
      if (i) chain.append(div("then", Desk.icon("chevron-right", 18)));
      const tile = div("fx" + (i === at ? " on" : ""), `<div class="fn"><b>${Effects.byType(f.type).name}</b><span></span></div><div class="switch"><i></i></div>`);
      Control.tap(tile, () => { picked[t.id] = i; App.rebuild(); });
      Control.tap(tile.querySelector(".switch"), () => { Song.change(() => { T().effects[i].on = !T().effects[i].on; }); App.dirty(); });
      chain.append(tile);
    });
    const presets = div("presets");
    for (const p of kind.presets) {
      const b = div("btn", p.name);
      Control.tap(b, () => { Song.change(() => { fx().params = { ...p.params }; }); App.dirty(); });
      presets.append(b);
    }
    const cells = div("cells");
    for (const k of kind.knobs) {
      cells.append(Control.make({ label: k.label, colour: Song.colour(T()), centred: kind.type === "eq" && k.k !== "focus",
        get: () => fx().params[k.k], set: v => { fx().params[k.k] = v; }, reset: () => kind.presets[0].params[k.k],
        text: () => Effects.show(kind.type, k.k, fx().params[k.k]) }));
    }
    box.append(chain, presets, div("gap"), cells, div("gap"));
    return {
      lay: () => Control.lay(cells, cells.children.length),
      draw() {
        chain.querySelectorAll(".fx").forEach((el, i) => {
          const f = T().effects[i], p = Effects.presetIndex(f), d = Effects.byType(f.type);
          el.classList.toggle("quiet", !f.on);
          el.querySelector("span").textContent = !f.on ? "Off" : p >= 0 ? d.presets[p].name : "Your own";
        });
        const p = Effects.presetIndex(fx());
        [...presets.children].forEach((b, i) => b.classList.toggle("on", i === p));
        for (const c of cells.children) c.draw();
        cells.classList.toggle("quiet", !fx().on);
      },
      touched() {},
    };
  }
  return { open };
})();

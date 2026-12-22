// The Sound page: a synth track's rows one at a time, large, with the curve over their knobs; a sampled or drum track's
// instrument and its six knobs. (An FM track has the same cells: its eight controls, no curve. Not in the demo.)
"use strict";
const SoundPage = (() => {
  const SAMPLED = [["bright", "Brightness", 1], ["resonance", "Resonance", 0], ["attack", "Attack", 0], ["release", "Release", 0], ["drive", "Drive", 0], ["tune", "Tune", 0.5]];
  const state = { row: "loud", presets: false };
  const div = (cls, html) => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html || ""; return e; };

  // The page of track t into box; returns what draws it and lays it out
  function open(box, t) {
    return t.kind === "synth" ? synth(box, t.id) : sampled(box, t.id);
  }

  function synth(box, id) {
    const T = () => Song.byId(id), s = () => T().synth;
    const mapped = () => Rows.mapped(s());
    const row = () => Rows.ROWS.find(r => r.id === state.row);
    let said = -1e4;
    const say = words => { said = performance.now(); scope.say(words, true); };
    const scope = ScopeView.make({ mapped, row, say, apply: o => { for (const k in o) s()[k] = Rows.keep(s(), k, o[k]); } });

    const head = div("shead");
    const preset = div("btn preset"), vary = div("btn", "Vary");
    preset.dataset.name = "Preset";
    Control.tap(preset, () => { state.presets = !state.presets; App.rebuild(); });
    // As Studio's: a small step from here, tried again and again by ear
    Control.tap(vary, () => { Song.change(() => Object.assign(s(), Rows.vary(s(), 0.08))); App.dirty(); });
    const tabs = div("rows");
    for (const r of Rows.ROWS) {
      const b = div("row" + (r.id === state.row ? " on" : ""), `<i style="background:${r.colour}"></i>${r.name}`);
      b.style.setProperty("--c", r.colour);
      Control.tap(b, () => { state.row = r.id; App.rebuild(); });
      tabs.append(b);
    }
    head.append(preset, vary, tabs);

    const cells = div("cells");
    for (const k of row().knobs) {
      const stepped = Steps.stepped(k.k);
      cells.append(Control.make({
        label: k.label, colour: row().colour, centred: k.centred && !stepped, stops: stepped ? Steps.count(k.k) : 0,
        get: () => stepped ? Steps.pos(s(), k.k) : Rows.value(s(), k.k),
        set: v => {
          if (!stepped) s()[k.k] = Rows.keep(s(), k.k, v);
          else if (Steps.fromPos(k.k, v) !== Steps.step(s(), k.k)) Object.assign(s(), Steps.set(s(), k.k, Steps.fromPos(k.k, v)));
        },
        reset: () => stepped ? 0 : Rows.presetKnobs(s())[k.k],
        text: () => k.text(mapped()),
      }));
    }
    box.append(head, scope, cells);
    // The presets lie over the curve and stay until closed, so one after another can be tried while playing
    if (state.presets) {
      const list = div("over");
      list.addEventListener("pointerdown", e => e.stopPropagation());   // not the points of the curve under it
      for (const p of Presets.LIST) {
        const b = div("btn", p.name);
        Control.tap(b, () => { Song.change(() => { T().synth = { ...p.synth }; T().preset = p.name; }); App.dirty(); });
        list.append(b);
      }
      scope.append(list);
    }
    return {
      lay: () => Control.lay(cells, cells.children.length),
      draw(now) {
        const turned = Rows.turned(s());
        preset.innerHTML = `<span class="${turned ? "off" : ""}">${T().preset}</span>` + Desk.icon("chevron-down", 18);
        preset.classList.toggle("on", state.presets);
        scope.querySelectorAll(".over .btn").forEach(b => b.classList.toggle("on", b.textContent === T().preset));
        for (const c of cells.children) c.draw();
        // What was turned last stays large for a moment, then what the row does
        if (now - said > 1500 && !Control.held.size) scope.say(row().summary(mapped()));
        scope.draw();
      },
      touched: el => say(el.words()),
    };
  }

  function sampled(box, id) {
    const T = () => Song.byId(id);
    const list = div("instruments");
    for (const name of Song.INSTRUMENTS[T().kind]) {
      const b = div("btn", name);
      Control.tap(b, () => { Song.change(() => { T().instrument = name; }); App.dirty(); });
      list.append(b);
    }
    const cells = div("cells");
    for (const [k, label, reset] of SAMPLED) {
      const get = () => T().sound[k] ?? reset;
      cells.append(Control.make({ label, colour: Song.colour(T()), centred: k === "tune", get, reset: () => reset,
        set: v => { T().sound[k] = v; }, text: () => Math.round(get() * 100) + "" }));
    }
    box.append(div("cap", T().kind === "drums" ? "Kit" : "Instrument"), list, cells);
    return {
      lay: () => Control.lay(cells, cells.children.length),
      draw() {
        for (const b of list.children) b.classList.toggle("on", b.textContent === T().instrument);
        for (const c of cells.children) c.draw();
      },
      touched() {},
    };
  }
  return { open, state };
})();

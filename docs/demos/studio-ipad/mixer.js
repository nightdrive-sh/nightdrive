// The Mixer page: every track and the master side by side. Volume is an upright slider whatever grip is picked, with the
// track's level beside it; Pan is a knob in the picked size, as a slider lying down would take the column's width.
"use strict";
const MixerPage = (() => {
  const div = (cls, html) => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html || ""; return e; };
  const [VOL, PAN] = Mix.LIST;
  const ctl = (T, d, more) => Control.make({
    label: d.label, centred: d.centred, get: () => (T()[d.k] - d.min) / (d.max - d.min), set: v => { T()[d.k] = d.min + v * (d.max - d.min); },
    reset: () => (d.reset - d.min) / (d.max - d.min), text: () => Mix.shown(d.k, T()[d.k]), ...more });
  function open(box) {
    const mixer = div("columns"), cols = [];
    for (const { id } of [...Song.song.tracks, Song.song.master]) {
      const T = () => Song.byId(id), colour = Song.colour(T());
      const col = div("col" + (id ? "" : " master"), `<div class="name"><i style="background:${colour}"></i><span>${T().name}</span></div>`);
      const vol = ctl(T, VOL, { grip: "slider", colour }), meter = div("meter", "<i></i>");
      vol.querySelector(".groove").append(meter);
      const parts = [vol];
      col.append(vol);
      if (id) {
        const pan = ctl(T, PAN, { grip: "knob", colour: "var(--muted)" });
        const mute = div("btn", "Mute"), solo = div("btn", "Solo");
        Control.tap(mute, () => { Song.change(() => { T().mute = !T().mute; }); App.dirty(); });
        Control.tap(solo, () => { Song.change(() => { T().solo = !T().solo; }); App.dirty(); });
        col.append(pan, mute, solo);
        parts.push(pan);
        Control.tap(col.firstChild, () => { Song.song.picked = id; App.dirty(); });
        cols.push({ T, col, parts, mute, solo, bar: meter.firstChild });
      } else {
        // The room the tracks' Pan, Mute and Solo take, so 80 is as high on the master's slider as on theirs
        const room = [ctl(T, { ...PAN, k: "volume" }, { grip: "knob" }), div("btn", "Mute"), div("btn", "Solo")];
        room.forEach(e => { e.style.visibility = "hidden"; });
        col.append(...room);
        cols.push({ T, col, parts, bar: meter.firstChild });
      }
      mixer.append(col);
    }
    box.append(mixer);
    return {
      lay() {},
      draw(now) {
        for (const c of cols) {
          const t = c.T();
          c.parts.forEach(p => p.draw());
          c.bar.style.clipPath = `inset(${(100 - Mix.meter(Song.level(t, now)) * 100).toFixed(1)}% 0 0 0)`;
          if (!t.id) continue;
          c.col.classList.toggle("on", Song.song.picked === t.id);
          c.col.classList.toggle("quiet", !Song.audible(t));
          c.mute.classList.toggle("on", t.mute); c.solo.classList.toggle("on", t.solo);
        }
      },
      touched() {},
    };
  }
  return { open };
})();

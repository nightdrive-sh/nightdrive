// The desk under every web demo (docs/demos/README.md): the wallpaper, the top bar and the black bottom bar, built here
// so that a demo only draws what it is about. Load it first thing in <body> (a plain script, not a module, so the page
// opens from file:// without a server); `Desk` is then there for the demo's own script.
//   <body class="no-topbar">     the desk without the top bar (also no-bottombar)
//   ?wall=URL                    another wallpaper (default: wallpapers/nightdrive.jpg in this repo)
//   Desk.bottom.left / .right    the bottom bar's two ends, empty: the demo puts its parts there
//   Desk.top.center              the top bar's middle (a print's time, a recording), empty
//   Desk.module(icon, text)      a module pill for the top bar's right end (Desk.top.mods.prepend(...) puts it first)
//   Desk.icon(name)              a Lucide icon as an <svg class="icon"> string (the names in ICONS below)
"use strict";
const Desk = (() => {
  const here = document.currentScript.src;
  // Lucide's paths (config/topbar/icons/lucide), only those the bar here draws; add one from there when a demo needs it
  const ICONS = {
    "bot": '<path d="M12 8V4H8"/><rect width="16" height="12" x="4" y="8" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M15 13v2"/><path d="M9 13v2"/>',
    "list-checks": '<path d="M13 5h8"/><path d="M13 12h8"/><path d="M13 19h8"/><path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "bluetooth": '<path d="m7 7 10 10-5 5V2l5 5L7 17"/>',
    "wifi": '<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.859a10 10 0 0 1 14 0"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/>',
    "volume-1": '<path d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z"/><path d="M16 9a5 5 0 0 1 0 6"/>',
    "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>',
    "battery-medium": '<path d="M10 14v-4"/><path d="M22 14v-4"/><path d="M6 14v-4"/><rect x="2" y="6" width="16" height="12" rx="2"/>',
    "menu": '<path d="M4 5h16"/><path d="M4 12h16"/><path d="M4 19h16"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "terminal": '<path d="M12 19h8"/><path d="m4 17 6-6-6-6"/>',
  };
  const icon = (name, size) => `<svg class="icon" viewBox="0 0 24 24"${size ? ` style="width:${size}px;height:${size}px"` : ""}>`
                             + `${ICONS[name] || ""}</svg>`;
  const el = (tag, cls, html) => { const e = document.createElement(tag); e.className = cls || ""; e.innerHTML = html || ""; return e; };
  const module = (name, text, size) => el("div", "pill", (name ? icon(name, size) : "") + (text ? `<span>${text}</span>` : ""));

  const params = new URLSearchParams(location.search);
  const desk = el("div"); desk.id = "desk";
  desk.style.backgroundImage = `url("${params.get("wall") || new URL("../../../wallpapers/nightdrive.jpg", here)}")`;

  // The top bar as it is by default: workspaces 1–5 (the first open, the fifth empty) and the drawer's dot, then the
  // modules that most desks show, sized as adjust.conf has them
  const top = el("div"); top.id = "topbar";
  const ws = el("div", "ws"), center = el("div", "center"), mods = el("div", "mods");
  [1, 2, 3, 4, 5].forEach(n => ws.append(el("div", "pill ws-n" + (n === 1 ? " active" : n === 5 ? " off" : ""), String(n))));
  ws.append(el("div", "pill ws-n off", "•"));
  [["list-checks"], ["bot", "", 18], ["bluetooth"], ["wifi", "", 17], ["volume-1", "", 17], ["monitor"],
   ["battery-medium", "80%", 19]].forEach(([n, t, s]) => mods.append(module(n, t, s)));
  const clock = module("", ""); mods.append(clock, module("menu", "", 15));
  const tick = () => {
    const d = new Date(), p = n => String(n).padStart(2, "0");
    clock.textContent = `${d.toLocaleDateString("en", { weekday: "short" })} ${d.getDate()}.${d.getMonth() + 1}. ${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  tick(); setInterval(tick, 10000);
  top.append(ws, center, mods);

  const bottom = el("div"); bottom.id = "bottombar";
  const left = el("div", "left"), right = el("div", "right");
  bottom.append(left, right);

  document.body.prepend(desk, top);
  document.body.append(bottom);
  return { icon, module, top: { el: top, ws, center, mods }, bottom: { el: bottom, left, right }, desk };
})();

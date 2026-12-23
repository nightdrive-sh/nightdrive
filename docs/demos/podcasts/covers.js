// The covers, drawn as SVG from a podcast's look: its ground, two colours and a motif. All made up for the demo.
"use strict";
const Covers = (() => {
  const range = n => [...Array(n).keys()];
  const M = {
    pixel: (a, b) => ["0011100", "0111110", "1101011", "1111111", "0100010", "1000001"].map((r, y) => [...r].map((c, x) => c === "1" ? `<rect shape-rendering="crispEdges" x="${58 + x * 12}" y="${92 + y * 12}" width="12" height="12" fill="${y > 3 ? b : a}"/>` : "").join("")).join(""),
    gear: (a, b) => `<g transform="translate(112 126)">${range(10).map(i => `<rect x="-8" y="-58" width="16" height="22" rx="3" fill="${b}" transform="rotate(${i * 36})"/>`).join("")}<circle r="44" fill="${b}"/><circle r="18" fill="${a}"/></g>`,
    fog: (a, b) => `<path d="M118 78h20l8 94h-36z" fill="${a}"/><rect x="116" y="64" width="24" height="16" fill="${b}"/><path d="M116 72 0 46v50z" fill="${b}" opacity=".35"/>${range(4).map(i => `<rect x="${-20 + i * 26}" y="${134 + i * 15}" width="190" height="7" rx="3.5" fill="${a}" opacity="${.25 + i * .12}"/>`).join("")}`,
    loaf: (a, b) => `<path d="M32 164c-8-52 22-74 68-74s76 22 68 74z" fill="${b}"/>${range(3).map(i => `<path d="M${64 + i * 34} 104l-16 30" stroke="${a}" stroke-width="8" stroke-linecap="round"/>`).join("")}`,
    orbit: (a, b) => `<circle cx="104" cy="128" r="26" fill="${b}"/>${[44, 62, 82].map((r, i) => `<ellipse cx="104" cy="128" rx="${r}" ry="${r * .42}" fill="none" stroke="${a}" stroke-width="2" opacity="${.9 - i * .22}" transform="rotate(-18 104 128)"/>`).join("")}<circle cx="178" cy="98" r="6" fill="${a}"/>`,
    term: (a, b) => `<rect x="28" y="92" width="144" height="82" rx="10" fill="${a}"/><path d="m46 116 16 14-16 14" fill="none" stroke="${b}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/><rect x="74" y="140" width="34" height="8" fill="${b}"/>`,
    sword: (a, b) => `<g transform="rotate(38 100 128)"><path d="M93 58l7-14 7 14v82H93z" fill="${a}"/><rect x="72" y="140" width="56" height="10" rx="5" fill="${b}"/><rect x="94" y="150" width="12" height="30" rx="4" fill="${b}"/></g>`,
    cart: (a, b) => `<path d="M46 84h108v92H124v-10H76v10H46z" fill="${a}"/><rect x="62" y="100" width="76" height="42" rx="4" fill="${b}"/>`,
    dice: (a, b) => `<g transform="rotate(-12 90 130)"><rect x="50" y="90" width="78" height="78" rx="14" fill="${a}"/>${[[70, 110], [108, 110], [89, 129], [70, 148], [108, 148]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="7" fill="${b}"/>`).join("")}</g>`,
    tundra: (a, b) => `<path d="M0 142 46 98l34 34 40-52 80 70v50H0z" fill="${a}" opacity=".85"/><path d="M0 168c50-18 120-18 200 0v32H0z" fill="${b}"/>`,
    map: (a, b) => `<path d="M30 96l46-12 48 12 46-12v80l-46 12-48-12-46 12z" fill="none" stroke="${a}" stroke-width="4"/><path d="M50 146c20-30 44 8 62-20" fill="none" stroke="${b}" stroke-width="5" stroke-dasharray="7 8"/><path d="m128 104 18 18m0-18-18 18" stroke="${b}" stroke-width="7"/>`,
    dish: (a, b) => `<path d="M46 98a62 62 0 0 0 88 74z" fill="${a}"/><path d="m92 134 34-34" stroke="${a}" stroke-width="5"/><circle cx="128" cy="98" r="8" fill="${b}"/><path d="M146 92a24 24 0 0 0-14-14m30 12a42 42 0 0 0-26-28" fill="none" stroke="${b}" stroke-width="5"/>`,
    moon: (a, b) => `<path d="M126 88a44 44 0 1 0 26 74 50 50 0 0 1-26-74z" fill="${a}"/><circle cx="154" cy="104" r="5" fill="${b}"/><circle cx="170" cy="134" r="3" fill="${b}"/>`,
    strings: (a, b) => `${range(4).map(i => `<path d="M${62 + i * 25} 84v98" stroke="${a}" stroke-width="${5 - i}"/>`).join("")}<path d="M24 162 176 106" stroke="${b}" stroke-width="7" stroke-linecap="round"/>`,
  };
  const made = {};
  function draw(p) {
    const [bg, a, b, motif] = p.look, lines = [];
    p.name.split(" ").forEach(w => { const l = lines[lines.length - 1]; if (l && (l + " " + w).length <= 13) lines[lines.length - 1] = l + " " + w; else lines.push(w); });
    const size = lines.length > 2 ? 21 : 25;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200"><rect width="200" height="200" fill="${bg}"/>${M[motif](a, b)}`
         + `<g font-family="Inter Variable, Inter, sans-serif" font-weight="800" font-size="${size}" letter-spacing="-.8" fill="${a}">${lines.map((l, i) => `<text x="16" y="${32 + i * (size + 1)}">${l}</text>`).join("")}</g></svg>`;
  }
  return { img: (p, cls = "") => `<img class="cover ${cls}" alt="" draggable="false" src="${made[p.id] || (made[p.id] = "data:image/svg+xml," + encodeURIComponent(draw(p)))}">` };
})();

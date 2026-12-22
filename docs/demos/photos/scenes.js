// The demo's photos, drawn: Scenes.draw(ctx, w, h, photo) paints the same picture at any size (a tile's 70 px, a zoomed
// one's 4000), as every shape is placed by the photo's own seeds and in parts of the picture's size, never in pixels.
// `look` gives a burst its light and place, `seed` what differs from one photo of the burst to the next.
"use strict";
const Scenes = (() => {
  const TAU = Math.PI * 2;
  const hsl = (h, s, l, a = 1) => `hsla(${h}, ${s}%, ${l}%, ${a})`;
  // The sky by the hour: [top, middle, horizon] and the light's colour, each [h, s, l]
  function light(p) {
    const h = new Date(p.t).getHours(), k = p.look % 5;
    if (p.scene === "aurora" || h >= 21 || h < 6) return { night: true, sky: [[232, 48, 8], [228, 42, 15], [218, 36, 25]], sun: [48, 60, 88] };
    if (h < 9) return { sky: [[214, 45, 58], [250 + k * 8, 34, 72], [18 + k * 5, 78, 80]], sun: [40, 100, 88] };
    if (h >= 18) return { low: true, sky: [[236 + k * 6, 40, 32], [330 + k * 7, 52, 54], [22 + k * 5, 92, 64]], sun: [36, 100, 74] };
    return { sky: [[208 + k * 2, 66, 48], [204, 62, 64], [198, 55, 84]], sun: [50, 100, 94] };
  }
  const css = (c, dl = 0, a = 1) => hsl(c[0], c[1], Math.max(0, Math.min(100, c[2] + dl)), a);
  function vertical(g, y0, y1, stops) {
    const f = g.createLinearGradient(0, y0, 0, y1);
    stops.forEach((s, i) => f.addColorStop(i / (stops.length - 1), s));
    return f;
  }
  function glow(g, x, y, r, col, a) {
    const f = g.createRadialGradient(x, y, 0, x, y, r);
    f.addColorStop(0, hsl(...col, a)); f.addColorStop(.25, hsl(...col, a * .45)); f.addColorStop(1, hsl(...col, 0));
    g.fillStyle = f; g.fillRect(x - r, y - r, r * 2, r * 2);
  }
  function sky(g, w, h, L, r, to = h) {
    g.fillStyle = vertical(g, 0, to, L.sky.map(c => css(c))); g.fillRect(0, 0, w, h);
    if (L.night) for (let i = 0; i < 90; i++) {
      g.fillStyle = `rgba(255,255,255,${.2 + r() * .7})`; const s = (.6 + r() * 1.4) * h / 700;
      g.fillRect(r() * w, r() * to, s, s);
    }
  }
  // A ridge's line: midpoints pushed up and down (rough: how jagged), 65 heights of 0–1
  function heights(r, rough) {
    const a = new Array(65).fill(0); a[0] = r(); a[64] = r();
    for (let s = 64, k = 1; s > 1; s /= 2, k *= rough) for (let i = s / 2; i < 64; i += s) a[i] = (a[i - s / 2] + a[i + s / 2]) / 2 + (r() - .5) * k;
    const lo = Math.min(...a), hi = Math.max(...a);
    return a.map(v => (v - lo) / (hi - lo || 1));
  }
  function ridge(g, w, h, a, base, amp, fill) {
    g.beginPath(); g.moveTo(0, h);
    a.forEach((v, i) => g.lineTo(i / 64 * w, base - v * amp));
    g.lineTo(w, h); g.fillStyle = fill; g.fill();
  }
  function spruce(g, x, y, s, fill) {
    g.fillStyle = fill; g.beginPath(); g.moveTo(x, y - s);
    for (let i = 1; i <= 4; i++) { const k = i / 4; g.lineTo(x + s * .24 * k, y - s + s * k * .94); g.lineTo(x + s * .13 * k, y - s + s * k * .9); }
    for (let i = 4; i >= 1; i--) { const k = i / 4; g.lineTo(x - s * .13 * k, y - s + s * k * .9); g.lineTo(x - s * .24 * k, y - s + s * k * .94); }
    g.fill();
  }
  function trees(g, w, h, r, base, size, count, fill) {
    for (let i = 0; i < count; i++) spruce(g, (i + r()) / count * w, base + r() * size * .25, size * (.55 + r() * .6), fill);
  }
  // What is above the line y, mirrored under it, darker, with a few ripples
  function water(g, w, h, y, L, r) {
    g.save(); g.translate(0, y * 2); g.scale(1, -1);
    g.drawImage(g.canvas, 0, 0, w, y, 0, 0, w, y); g.restore();
    g.fillStyle = vertical(g, y, h, [css(L.sky[0], -8, .25), css(L.sky[0], -14, .7)]); g.fillRect(0, y, w, h - y);
    for (let i = 0; i < 46; i++) {
      const k = r(), yy = y + (h - y) * k * k;
      g.fillStyle = css(L.sky[2], 6, .05 + r() * .14); g.fillRect(r() * w - w * .1, yy, w * (.05 + r() * .25), h * .0016 * (1 + k * 3));
    }
  }

  const DRAW = {
    mountains(g, w, h, p, L, a, r) {
      sky(g, w, h, L, r, h * .7);
      const sx = w * (.2 + a() * .6), sy = h * (.24 + a() * .16);
      glow(g, sx, sy, h * .6, L.sun, L.night ? .3 : .8);
      const hue = L.sky[1][0], winter = [0, 1, 2, 11].includes(new Date(p.t).getMonth());
      for (let i = 0; i < 4; i++) {
        const y = h * (.6 + i * .12), amp = h * (.42 - i * .085), H = heights(a, .55), l = L.night ? 24 - i * 6 : 62 - i * 14;
        ridge(g, w, h, H, y, amp, vertical(g, y - amp, y + h * .1, [hsl(hue + (L.night ? 0 : -i * 12), 26, l + (winter ? 16 : 0)), hsl(hue, 22, l + 12)]));
        if (i < 2) {         // snow on the tops: the same line, cut lower
          g.save(); g.beginPath(); H.forEach((v, j) => g.lineTo(j / 64 * w, y - v * amp));
          for (let j = 64; j >= 0; j--) g.lineTo(j / 64 * w, y - Math.max(0, H[j] - Math.max(0, H[j] - .55) * (.45 + (j * 37 % 11) / 22)) * amp);
          g.fillStyle = L.night ? hsl(220, 30, 60, .5) : hsl(L.sun[0], 40, 96, .82); g.fill(); g.restore();
        }
      }
      trees(g, w, h, r, h * 1.0, h * .15, 26, L.night ? "#070a10" : hsl(hue - 60, 26, 13));
    },
    lake(g, w, h, p, L, a, r) {
      const y = h * (.5 + a() * .12);
      sky(g, w, h, L, r, y);
      glow(g, w * (.15 + a() * .7), y - h * (.04 + a() * .18), h * .55, L.sun, L.night ? .3 : .85);
      ridge(g, w, h, heights(a, .45), y, h * .14, css(L.sky[1], L.night ? 2 : -16));
      ridge(g, w, h, heights(a, .5), y, h * .07, css(L.sky[0], L.night ? -2 : -22));
      trees(g, w, h, a, y, h * .1, 44, L.night ? "#05080e" : hsl(L.low ? 250 : 170, 26, 15));
      const cab = a() < .5, cx = w * (.2 + a() * .6), s = h * .06;
      if (cab) {
        g.fillStyle = "#1c0f10"; g.fillRect(cx, y - s, s * 1.7, s);
        g.fillStyle = "#8c2f28"; g.fillRect(cx + s * .06, y - s * .95, s * 1.58, s * .95);
        g.fillStyle = "#221a22"; g.beginPath(); g.moveTo(cx - s * .15, y - s * .9); g.lineTo(cx + s * .85, y - s * 1.6); g.lineTo(cx + s * 1.85, y - s * .9); g.fill();
        g.fillStyle = L.night || L.low ? "#ffd27a" : "#e8e2d4"; g.fillRect(cx + s * .3, y - s * .65, s * .35, s * .35); g.fillRect(cx + s, y - s * .65, s * .35, s * .35);
      }
      water(g, w, h, y, L, r);
      if (r() < .6) {                        // a jetty in front
        const jx = w * (.25 + r() * .5); g.fillStyle = hsl(24, 18, L.night ? 7 : 17);
        g.beginPath(); g.moveTo(jx - w * .09, h); g.lineTo(jx - w * .012, y + (h - y) * .35); g.lineTo(jx + w * .012, y + (h - y) * .35); g.lineTo(jx + w * .09, h); g.fill();
      }
    },
    sea(g, w, h, p, L, a, r) {
      const y = h * (.42 + a() * .16), sx = w * (.2 + a() * .6), sy = y - h * (L.low ? .05 : .22);
      sky(g, w, h, L, r, y); glow(g, sx, sy, h * .7, L.sun, .9);
      g.fillStyle = css(L.sun, 4); g.beginPath(); g.arc(sx, sy, h * .035, 0, TAU); g.fill();
      for (let i = 0; i < 5; i++) { g.fillStyle = css(L.sky[2], 6, .22); g.beginPath(); g.ellipse(a() * w, y * (.2 + a() * .6), w * (.1 + a() * .2), h * .012, 0, 0, TAU); g.fill(); }
      g.fillStyle = vertical(g, y, h, [css(L.sky[1], -6), hsl(205, 50, L.night ? 7 : 24)]); g.fillRect(0, y, w, h - y);
      for (let i = 0; i < 120; i++) {          // the light on the water
        const k = r(), yy = y + (h - y) * k; g.fillStyle = css(L.sun, 0, .1 + r() * .45);
        const ww = w * (.01 + r() * .05) * (.4 + k); g.fillRect(sx + (r() - .5) * w * (.05 + k * .4) - ww / 2, yy, ww, h * .003 * (.6 + k * 2));
      }
      if (a() < .6) {                          // a sail
        const bx = w * (.15 + r() * .7), s = h * (.08 + a() * .08), by = y + h * .03;
        g.fillStyle = "#f4efe6"; g.beginPath(); g.moveTo(bx, by - s); g.lineTo(bx, by); g.lineTo(bx + s * .55, by); g.fill();
        g.fillStyle = "#d8d0c4"; g.beginPath(); g.moveTo(bx - s * .05, by - s * .85); g.lineTo(bx - s * .05, by); g.lineTo(bx - s * .4, by); g.fill();
        g.fillStyle = "#2a2430"; g.beginPath(); g.moveTo(bx - s * .5, by + s * .04); g.lineTo(bx + s * .65, by + s * .04); g.lineTo(bx + s * .45, by + s * .18); g.lineTo(bx - s * .35, by + s * .18); g.fill();
      }
      g.fillStyle = hsl(36, 44, L.night ? 14 : L.low ? 44 : 74); g.beginPath(); g.moveTo(0, h); g.lineTo(0, h * .93);
      g.quadraticCurveTo(w * .5, h * (.84 + r() * .08), w, h * .97); g.lineTo(w, h); g.fill();
    },
    forest(g, w, h, p, L, a, r) {
      const m = new Date(p.t).getMonth(), autumn = m > 7 && m < 11, hue = () => autumn ? 14 + a() * 40 : 95 + a() * 50;
      g.fillStyle = vertical(g, 0, h, L.night ? ["#0a1018", "#121d24"] : [hsl(60, 50, 88), hsl(autumn ? 40 : 90, 45, 62)]); g.fillRect(0, 0, w, h);
      glow(g, w * (.3 + a() * .4), h * .3, h * .7, [52, 90, 90], L.night ? .1 : .9);
      for (let k = 0; k < 4; k++) {
        const l = L.night ? 16 - k * 3 : 62 - k * 14, n = 14 - k * 3;
        for (let i = 0; i < n; i++) {           // trunks and crowns, the nearer the darker
          const x = (i + r() * .8) / n * w, tw = w * (.006 + k * .006);
          g.fillStyle = hsl(28, 20, l * .6); g.fillRect(x - tw / 2, 0, tw, h * (.72 + k * .08));
          for (let j = 0; j < 4; j++) { g.fillStyle = hsl(hue(), autumn ? 70 : 42, l + r() * 8, .55); g.beginPath(); g.ellipse(x + (r() - .5) * w * .14, h * r() * .42, w * (.05 + r() * .05), h * (.04 + r() * .06), 0, 0, TAU); g.fill(); }
        }
      }
      g.fillStyle = vertical(g, h * .68, h, [hsl(autumn ? 30 : 88, 45, L.night ? 10 : 42), hsl(autumn ? 22 : 100, 40, L.night ? 5 : 18)]);
      ridge(g, w, h, heights(r, .4), h * .78, h * .08, g.fillStyle);
      const px = w * (.35 + a() * .3); g.fillStyle = hsl(36, 34, L.night ? 14 : 66, .8);
      g.beginPath(); g.moveTo(px - w * .16, h); g.quadraticCurveTo(px + w * .06, h * .86, px, h * .75); g.lineTo(px + w * .02, h * .75); g.quadraticCurveTo(px + w * .16, h * .87, px + w * .14, h); g.fill();
    },
    snow(g, w, h, p, L, a, r) {
      sky(g, w, h, L, r, h * .62); glow(g, w * (.2 + a() * .6), h * .4, h * .6, L.sun, L.night ? .25 : .8);
      const l = L.night ? 26 : L.low ? 70 : 90, hue = L.low ? 290 : 214;
      ridge(g, w, h, heights(a, .5), h * .64, h * .26, hsl(hue, 30, l - 14));
      trees(g, w, h, a, h * .66, h * .16, 30, hsl(210, 24, L.night ? 8 : 26));
      ridge(g, w, h, heights(a, .35), h * .74, h * .1, vertical(g, h * .62, h, [hsl(hue, 34, l - 2), hsl(hue, 40, l - 22)]));
      for (let i = 0; i < 7; i++) {
        const x = r() * w, s = h * (.18 + r() * .22), y = h * (.8 + r() * .14); spruce(g, x, y, s, hsl(200, 26, L.night ? 7 : 18));
        g.save(); g.translate(-s * .02, -s * .03); g.globalAlpha = .75; spruce(g, x, y - s * .34, s * .62, hsl(hue, 30, Math.min(97, l + 4))); g.restore();
      }
      ridge(g, w, h, heights(r, .35), h * .96, h * .1, vertical(g, h * .86, h, [hsl(hue, 30, Math.min(98, l + 5)), hsl(hue, 40, l - 14)]));
      for (let i = 0; i < 70; i++) { g.fillStyle = "rgba(255,255,255,.7)"; g.beginPath(); g.arc(r() * w, r() * h, h * (.001 + r() * .004), 0, TAU); g.fill(); }
    },
    aurora(g, w, h, p, L, a, r) {
      sky(g, w, h, L, r, h);
      g.save(); g.globalCompositeOperation = "lighter";
      for (let b = 0; b < 3; b++) {
        const y = h * (.3 + b * .12), ph = a() * 9, hue = b === 2 ? 290 : 135 + a() * 30;
        for (let i = 0; i < 70; i++) {
          const x = i / 69 * w, yy = y + Math.sin(i * .09 + ph) * h * .09 + Math.sin(i * .23 + ph) * h * .03, len = h * (.16 + .16 * Math.abs(Math.sin(i * .31 + ph)));
          g.fillStyle = vertical(g, yy - len, yy + h * .05, [hsl(hue, 80, 50, 0), hsl(hue, 85, 55, .22), hsl(hue, 90, 60, 0)]); g.fillRect(x - w * .012, yy - len, w * .024, len + h * .05);
        }
      }
      g.restore();
      ridge(g, w, h, heights(a, .5), h * .86, h * .16, "#0c1420"); trees(g, w, h, a, h * .96, h * .2, 22, "#04070c");
      ridge(g, w, h, heights(r, .3), h * .98, h * .06, hsl(200, 30, 18));
    },
    city(g, w, h, p, L, a, r) {
      sky(g, w, h, L, r, h * .85); glow(g, w * a(), h * .75, h * .7, [28, 90, 62], .5);
      const dark = L.night || L.low;
      for (let k = 0; k < 3; k++) {
        let x = -w * .02; const l = dark ? 20 - k * 6 : 66 - k * 17;
        while (x < w) {
          const bw = w * (.05 + a() * .08), bh = h * (.24 + a() * .34 - k * .04), y = h * (.82 + k * .09) - bh;
          g.fillStyle = hsl(L.sky[0][0], 22, l); g.fillRect(x, y, bw * .96, h);
          if (a() < .2) g.fillRect(x + bw * .45, y - h * .06, bw * .06, h * .06);
          const c = 4, rows = Math.floor(bh / (h * .032));
          for (let i = 0; i < c; i++) for (let j = 0; j < rows; j++) if (a() < (dark ? .42 : .7)) {
            g.fillStyle = dark ? hsl(36 + a() * 16, 90, 66, .85) : hsl(210, 30, 86, .4); g.fillRect(x + bw * (.1 + i * .21), y + h * (.014 + j * .032), bw * .11, h * .016);
          }
          x += bw;
        }
      }
      g.fillStyle = dark ? "#0a0a12" : "#4a4a56"; g.fillRect(0, h * .95, w, h);
      if (dark) for (let i = 0; i < 16; i++) glow(g, r() * w, h * (.93 + r() * .05), h * (.02 + r() * .05), [r() < .5 ? 8 : 44, 100, 66], .9);
    },
    flowers(g, w, h, p, L, a, r) {
      const u = Math.min(w, h), green = 90 + a() * 40, hue = [340, 285, 48, 12, 220][Math.floor(a() * 5)];
      g.fillStyle = vertical(g, 0, h, [hsl(green, 36, L.night ? 14 : 56), hsl(green + 20, 44, L.night ? 8 : 24)]); g.fillRect(0, 0, w, h);
      for (let i = 0; i < 26; i++) glow(g, r() * w, r() * h, u * (.06 + r() * .16), [r() < .4 ? hue : green + r() * 40, 60, 72], .4);
      const bloom = (x, y, s, blur) => {
        g.strokeStyle = hsl(green, 40, 26, blur); g.lineWidth = s * .09; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + s * .3, y + s * 1.4, x + s * .1, h * 1.1); g.stroke();
        const n = 9;
        for (let ring = 0; ring < 2; ring++) for (let i = 0; i < n; i++) {
          g.save(); g.translate(x, y); g.rotate(i / n * TAU + ring * .35); g.fillStyle = hsl(hue + ring * 8, 74, 58 + ring * 10 + i % 2 * 5, blur);
          g.beginPath(); g.ellipse(0, -s * (.56 - ring * .16), s * .2, s * (.48 - ring * .12), 0, 0, TAU); g.fill(); g.restore();
        }
        g.fillStyle = hsl(44, 90, 56, blur); g.beginPath(); g.arc(x, y, s * .2, 0, TAU); g.fill();
        g.fillStyle = hsl(28, 80, 40, blur * .6); for (let i = 0; i < 14; i++) { const q = r() * TAU, d = r() * s * .16; g.beginPath(); g.arc(x + Math.cos(q) * d, y + Math.sin(q) * d, s * .018, 0, TAU); g.fill(); }
      };
      for (let i = 0; i < 4; i++) bloom(r() * w, h * (.2 + r() * .7), u * (.08 + r() * .08), .55);
      bloom(w * (.36 + r() * .28), h * (.36 + r() * .2), u * (.24 + r() * .1), 1);
    },
    coffee(g, w, h, p, L, a, r) {
      const u = Math.min(w, h), base = [26 + a() * 14, 34, 20 + a() * 46];
      g.fillStyle = css(base); g.fillRect(0, 0, w, h);
      for (let i = 0; i < 7; i++) { g.fillStyle = css(base, (i % 2 ? -4 : 3)); g.fillRect(0, i / 7 * h, w, h / 7 - h * .003); }
      glow(g, 0, 0, w * .9, [44, 80, 90], .35);
      const disc = (x, y, s, c) => { g.fillStyle = c; g.beginPath(); g.arc(x, y, s, 0, TAU); g.fill(); };
      const x = w * (.4 + r() * .2), y = h * (.42 + r() * .16), s = u * .3;
      disc(x + s * .1, y + s * .14, s * 1.04, "rgba(0,0,0,.28)"); disc(x, y, s, hsl(a() * 360, 24, 86)); disc(x, y, s * .8, hsl(a() * 360, 20, 92));
      if (a() < .5) { disc(x, y, s * .6, "#f7f2ea"); disc(x, y, s * .53, "#6b3f22"); disc(x, y, s * .4, "#c99a68"); for (let i = 0; i < 4; i++) { g.fillStyle = "#f2e2c6"; g.beginPath(); g.ellipse(x, y - s * .2 + i * s * .13, s * (.09 + i * .045), s * .05, 0, 0, TAU); g.fill(); } }
      else for (let i = 0; i < 26; i++) { const q = r() * TAU, d = Math.sqrt(r()) * s * .58; disc(x + Math.cos(q) * d, y + Math.sin(q) * d, s * (.07 + r() * .09), hsl([8, 44, 100, 24, 350][i % 5], 68, 46 + r() * 14)); }
      g.save(); g.translate(x + s * 1.35, y); g.rotate(.12 + r() * .2); g.fillStyle = "#d9d6d2"; g.fillRect(-s * .035, -s * .3, s * .07, s * 1.1); g.beginPath(); g.ellipse(0, -s * .45, s * .13, s * .22, 0, 0, TAU); g.fill(); g.restore();
    },
    balloons(g, w, h, p, L, a, r) {
      sky(g, w, h, L, r, h * .9); glow(g, w * a(), h * .7, h * .8, L.sun, L.night ? .2 : .7);
      for (let i = 0; i < 6; i++) { g.fillStyle = "rgba(255,255,255,.16)"; g.beginPath(); g.ellipse(a() * w, h * (.1 + a() * .6), w * (.1 + a() * .14), h * (.012 + a() * .02), 0, 0, TAU); g.fill(); }
      for (let i = 0; i < 7; i++) {
        const s = h * (.04 + i * .019) * (.8 + a() * .4), x = a() * w + (r() - .5) * w * .05, y = h * (.16 + a() * .46), hue = a() * 360;
        g.save(); g.beginPath(); g.arc(x, y, s, Math.PI * .93, Math.PI * .07); g.quadraticCurveTo(x + s * .8, y + s * .7, x + s * .2, y + s * 1.35); g.lineTo(x - s * .2, y + s * 1.35); g.quadraticCurveTo(x - s * .8, y + s * .7, x - s * .98, y + s * .2); g.clip();
        for (let j = 0; j < 7; j++) { g.fillStyle = hsl(hue + (j % 2) * 34, 74, (L.night ? 34 : 58) + (j % 2) * 10 - j * 3); g.fillRect(x - s + j * s * 2 / 7, y - s, s * 2 / 7 + 1, s * 3); }
        g.restore(); g.fillStyle = "#4a2f22"; g.fillRect(x - s * .15, y + s * 1.5, s * .3, s * .22);
      }
      ridge(g, w, h, heights(a, .42), h * .92, h * .14, css(L.sky[1], -20)); ridge(g, w, h, heights(r, .4), h * .98, h * .08, hsl(100, 26, L.night ? 6 : 20));
    },
    wall(g, w, h, p, L, a) {
      const hue = a() * 360; g.fillStyle = vertical(g, 0, h, [hsl(hue, 50, 10), hsl(hue + 40, 60, 28)]); g.fillRect(0, 0, w, h);
      for (let i = 0; i < 7; i++) ridge(g, w, h, heights(a, .25), h * (.5 + i * .09), h * .3, vertical(g, h * .2, h, [hsl(hue + 40 + i * 14, 70, 60 - i * 5, .55), hsl(hue + i * 10, 60, 14, .9)]));
    },
    shot(g, w, h, p, L, a, r) {
      g.fillStyle = vertical(g, 0, h, ["#2a1c3c", "#54305c"]); g.fillRect(0, 0, w, h); g.fillStyle = "#000"; g.fillRect(0, 0, w, h * .035);
      const cols = 1 + Math.floor(a() * 3), m = w * .012, cw = (w - m * (cols + 1)) / cols;
      for (let i = 0; i < cols; i++) {
        const x = m + i * (cw + m), y = h * .055, H = h * .925; g.fillStyle = "#171822"; g.fillRect(x, y, cw, H);
        if (a() < .5) { g.fillStyle = "#1f202e"; g.fillRect(x, y, cw * .24, H); for (let j = 0; j < 8; j++) { g.fillStyle = j === 1 ? "#6d4a86" : "#3a3b50"; g.fillRect(x + cw * .03, y + H * (.08 + j * .06), cw * (.09 + a() * .08), h * .012); } }
        for (let j = 0; j < 22; j++) { g.fillStyle = ["#4a4b62", "#5b4a70", "#6b5a3a", "#3f5a4a"][Math.floor(r() * 4)]; g.fillRect(x + cw * .3, y + H * (.07 + j * .04), cw * (.1 + r() * .5), h * .011); }
      }
    },
  };
  function draw(g, w, h, p) {
    const L = light(p);
    (DRAW[p.scene] || DRAW.lake)(g, w, h, p, L, Lib.rng(p.look), Lib.rng(p.seed));
  }
  // The colour a photo has until its picture is there
  function tone(p) {
    if (p.tone) return p.tone;
    const L = light(p), of = { forest: [L.night ? 200 : 80, 26, L.night ? 11 : 34], flowers: [100, 28, 32], coffee: [30, 26, 34], shot: [260, 16, 16], wall: [p.look % 360, 34, 24] };
    const c = of[p.scene] || [L.sky[1][0], L.sky[1][1] * .55, L.sky[1][2] * .62];
    return p.tone = css(c);
  }
  return { draw, tone };
})();

// The pictures at two sizes, made as they come into sight, a few milliseconds' worth a frame, the latest asked first: a
// fast scroll shows each photo's colour, then the picture fades in, as an app reading thumbnails from disk would
const Thumbs = (() => {
  const SIZES = { s: { side: 72, keep: 3000 }, l: { side: 420, keep: 260 } };
  const got = { s: new Map(), l: new Map() };
  let queue = [];
  function make(p, size) {
    const c = document.createElement("canvas"), side = SIZES[size].side, k = side / Math.max(p.ar, 1 / p.ar, 1.2);
    c.width = Math.round(p.ar >= 1 ? k * p.ar : k); c.height = Math.round(p.ar >= 1 ? k : k / p.ar);
    Scenes.draw(c.getContext("2d"), c.width, c.height, p);
    const t = { c, born: performance.now() };
    got[size].set(p.id, t);
    if (got[size].size > SIZES[size].keep) got[size].delete(got[size].keys().next().value);
    return t;
  }
  // The best there is now for a tile px wide, asking for the right one when it isn't made yet
  function get(p, px) {
    const size = px > 74 ? "l" : "s", t = got[size].get(p.id);
    if (t) { got[size].delete(p.id); got[size].set(p.id, t); return t; }
    queue.push([p, size]);
    return got[size === "l" ? "s" : "l"].get(p.id) || null;
  }
  // Called once a frame, after the drawing: true when something new came
  function work(ms = 9) {
    if (!queue.length) return false;
    const end = performance.now() + ms, q = queue; queue = [];
    let made = 0;
    for (const [p, size] of q) { if (performance.now() > end) break; if (!got[size].has(p.id)) make(p, size); made++; }
    return made > 0;
  }
  return { get, work, now: (p, size = "l") => got[size].get(p.id) || make(p, size) };
})();

// The pieces every view is made of. A view gives blocks, each with its height, and pages() lays them on as many pages
// as they need: the page never scrolls, and nothing is cut in two.
var M = 64, HEAD = 128, PAGER = 112;

function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); }
function img(name, px, cls) { return '<img src="img/' + name + '.png" width="' + px + '" height="' + px + '" alt=""' + (cls ? ' class="' + cls + '"' : "") + '>'; }
function act(name, arg) { return ' data-act="' + name + '"' + (arg === undefined ? "" : ' data-arg="' + arg + '"'); }
function two(n) { return n < 10 ? "0" + n : "" + n; }
function clock() { return DATA.hour + ":" + two(DATA.minute); }
function deg(t) { return t.toFixed(1) + "°"; }

// Placed by hand: there is no flexbox to lay it out
function at(x, y, w, h, html, cls, more) {
  return '<div class="at ' + (cls || "") + '" style="left:' + x + "px;top:" + y + "px;width:" + w + "px" + (h ? ";height:" + h + "px" : "") + '"' + (more || "") + ">" + html + "</div>";
}

function asof() {
  return S.state === "offline" ? '<div class="asof off"' + act("fetch") + ">Offline · from " + clock() + "</div>"
    : '<div class="asof"' + act("fetch") + ">" + img("refresh", 32) + "Fetched " + clock() + "</div>";
}
function head(name) { return '<div class="head"><div class="name">' + name + "</div>" + asof() + "</div>"; }

// A button that needs the computer: without it, grey and not to be tapped
function button(w, html, name, arg, on) {
  var off = S.state === "offline";
  return '<div class="btn' + (off ? " no" : on ? " on" : "") + '" style="width:' + w + 'px"' + (off ? "" : act(name, arg)) + ">" + html + "</div>";
}
function iconButton(w, icon, name, arg) { return button(w, img(icon, 54), name, arg); }

// blocks: [{ h, html, keep }] (keep: a heading, not left alone at a page's foot) → pages of html in a box w × h under the head, and under
// `over` px more of what the view itself keeps there
function pages(name, blocks, box, over) {
  function split(room) {
    var out = [""], used = 0, i, b, need;
    for (i = 0; i < blocks.length; i++) {
      b = blocks[i];
      need = b.h + (b.keep && blocks[i + 1] ? blocks[i + 1].h : 0);
      if (used && used + need > room) { out.push(""); used = 0; }
      out[out.length - 1] += '<div style="height:' + b.h + 'px;overflow:hidden">' + b.html + "</div>";
      used += b.h;
    }
    return out;
  }
  var top = HEAD + (over || 0), room = box.h - top, w = box.w - 2 * M, list = split(room), n, third = Math.floor(w / 3);
  if (list.length > 1) list = split(room - PAGER);
  n = S.page = Math.max(0, Math.min(S.page, list.length - 1));
  S.pages = list.length;
  return head(name) + '<div class="body" style="top:' + top + "px;width:" + w + "px;height:" + (list.length > 1 ? room - PAGER : room) + 'px">' + list[n] + "</div>" +
    (list.length < 2 ? "" : '<div class="pager" style="width:' + w + 'px">' +
      '<div style="width:' + third + 'px"' + (n ? act("turn", -1) + ">‹ Previous" : ">") + "</div>" +
      '<div class="mid" style="width:' + third + 'px">' + (n + 1) + " of " + list.length + "</div>" +
      '<div class="right" style="width:' + third + 'px"' + (n < list.length - 1 ? act("turn", 1) + ">Next ›" : ">") + "</div></div>");
}

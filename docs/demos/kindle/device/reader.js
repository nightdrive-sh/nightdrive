// Reader: Companion's three lists, five stories a page, and a story over the whole screen, turned from its edges.
var SOURCES = [["new", "New"], ["later", "Read later"], ["saved", "Saved"]];
var SIZES = [[44, 66], [50, 74], [38, 58]];      // the text's size and line in px: 10.5, 12 and 9 pt

function stories(source) {
  var out = [], i, s;
  for (i = 0; i < STORIES.length; i++) {
    s = STORIES[i];
    if (source === "new" || (source === "later" && s.later) || (source === "saved" && s.saved)) out.push(i);
  }
  return out;
}
function unread() { var n = 0, i; for (i = 0; i < STORIES.length; i++) if (!STORIES[i].read) n++; return n; }

function readerView(box) {
  var w = box.w - 2 * M, list = stories(S.source), blocks = [], tabs = "", third = Math.floor(w / 3), i, s;
  for (i = 0; i < 3; i++) tabs += '<div style="width:' + third + 'px"' + (S.source === SOURCES[i][0] ? ' class="on"' : "") + act("source", SOURCES[i][0]) + ">" + SOURCES[i][1] + "</div>";
  for (i = 0; i < list.length; i++) {
    s = STORIES[list[i]];
    blocks.push({ h: 192, html: '<div class="' + (s.read ? "read" : "") + (i ? " line" : "") + '" style="height:192px;padding-top:14px"' + act("story", list[i]) + '><div class="small cut">' + s.feed + " · " + s.ago +
      (s.later && S.source !== "later" ? " · Read later" : "") + '</div><div class="rd-title">' + s.title + "</div></div>" });
  }
  if (!list.length) blocks.push({ h: 192, html: '<div class="small" style="padding-top:60px">Nothing here</div>' });
  // The lists' names stay on every page, over the stories: the pages are laid in what is left under them
  return '<div class="tabs at" style="left:' + M + "px;top:" + HEAD + "px;width:" + w + 'px">' + tabs + "</div>" +
    pages("Reader", blocks, box, 100);
}

function storyHtml(s, line) {
  var out = '<div class="small" style="line-height:' + line + 'px">' + s.feed + " · " + s.ago + '</div><h1 style="font-size:' + Math.floor(line * .82) + 'px">' + s.title + "</h1>", i, kind, text;
  // Every height is a whole number of lines, so that a page's edge never falls on one
  if (s.img) out += '<div style="height:' + Math.ceil(450 / line) * line + 'px;padding-top:16px"><img src="img/story.png" width="928" height="420" alt=""></div>';
  for (i = 0; i < s.text.length; i++) {
    kind = s.text[i].charAt(0); text = s.text[i].slice(2);
    out += kind === "h" ? '<h2 style="padding-top:' + line + 'px">' + text + "</h2>" : "<p" + (i && s.text[i - 1].charAt(0) === "p" ? ' class="more"' : "") + ">" + text + "</p>";
  }
  return out;
}

function storyView() {
  var s = STORIES[S.story], size = SIZES[S.size], line = size[1], h = Math.floor(1180 / line) * line, last;
  // Drawn once out of sight to see how long it is, then moved up a page at a time
  var probe = document.createElement("div");
  probe.className = "story"; probe.style.cssText = "visibility:hidden;font-size:" + size[0] + "px;line-height:" + line + "px";
  probe.innerHTML = storyHtml(s, line);
  document.body.appendChild(probe);
  S.pages = Math.max(1, Math.ceil(probe.offsetHeight / h));
  document.body.removeChild(probe);
  S.page = Math.min(S.page, S.pages - 1);
  last = S.page === S.pages - 1;
  return at(40, 8, 260, 104, "‹ Reader", "back mid", act("back")) +
    '<div id="later" class="at" style="left:640px;top:12px">' + laterButton() + "</div>" +
    at(912, 12, 120, 0, '<div class="btn"' + act("size") + ">Aa</div>") +
    '<div class="story" style="top:140px;height:' + h + "px;font-size:" + size[0] + "px;line-height:" + line + 'px"><div style="margin-top:-' + S.page * h + 'px">' + storyHtml(s, line) + "</div></div>" +
    at(72, 1352, 420, 0, s.feed, "small cut") + at(700, 1352, 300, 0, S.page + 1 + " of " + S.pages, "small right") +
    (last && S.story < STORIES.length - 1 ? at(396, 1326, 280, 0, '<div class="btn"' + act("story", S.story + 1) + ">Next story ›</div>") : "");
}
function laterButton() { return button(250, "Read later", "later", undefined, STORIES[S.story].later); }

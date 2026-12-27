// Which of Claude's messages in a conversation should be read from its start (#5889), for toend.js: one that came, or
// grew as it streams in, taller than the log. The log's end would show its last lines and hide where it begins.
// The views draw their lines anew with every change, so a message is known again by how it begins and its place among
// the others, and by how tall it was. Each is given once: after that its end is followed by the user's own will.
const HEAD = 80;           // characters of a message's beginning that tell it from the others

const OVER_PX = 8;         // over its first line at most: less than the lines' gap, so none of the one before shows

const same = (a, b) => a === b || (!!a && !!b && (a.startsWith(b) || b.startsWith(a)));   // a streamed one has only begun

export function answerStart(log) {
  let known = null;        // the messages as last seen, [{ head, height, el, given }]; null: the next look only learns them
  let width = 0;
  const pad = side => parseFloat(getComputedStyle(log)[side]) || 0;
  return {
    // The first message that got too tall for the log since the last look, or null. Of several that came at once the
    // first, so none is passed by unread. A log out of sight (another pane shows) is looked at once it is back
    look() {
      if (!log.clientHeight) return null;
      // Working under it (working.js) takes its part of what is in sight: the end would hide the first line for it
      const foot = log.querySelector(".cworking")?.offsetHeight, under = foot ? foot + pad("rowGap") : 0;
      const most = log.clientHeight - pad("paddingTop") - pad("paddingBottom") - under, old = [...(known || [])];
      // a log of another width (an iPad's panel, a phone turned) lays every message out anew: none of them came
      const learn = !known || log.offsetWidth !== width;
      let tall = null;
      width = log.offsetWidth;       // not clientWidth: a first scrollbar takes some of that
      known = [...log.querySelectorAll(".msg.claude")].map(el => {
        const head = el.textContent.trim().slice(0, HEAD), height = el.getBoundingClientRect().height;
        const i = old.findIndex(m => same(m.head, head));
        const m = i < 0 ? { height: 0 } : old.splice(i, 1)[0];
        // only one that grew: a keyboard that makes the log shorter makes no message a new one
        const over = height > most;
        if (!learn && !tall && over && height > m.height + 1 && !m.given) tall = m;
        if (over && (learn || height > m.height + 1)) m.given = true;
        return Object.assign(m, { head, height, el });
      });
      return tall;
    },
    has: m => !!known?.includes(m),
    // Where the log is scrolled to when m's first line is at its top, or at its end when that comes first
    top(m) {
      const at = log.scrollTop + m.el.getBoundingClientRect().top - log.getBoundingClientRect().top - log.clientTop - Math.min(pad("paddingTop"), OVER_PX);
      return Math.max(0, Math.min(at, log.scrollHeight - log.clientHeight));
    },
    forget() { known = null; },
  };
}

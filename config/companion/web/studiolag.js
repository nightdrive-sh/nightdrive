// The control surface's delay from this device (#5726, studiolag.html): empty changes sent as a drag's would be, one at
// a time, each timed until Studio's window has answered. The sound changes a little after half of that.
const TIMES = 300;
const PAUSE = 33;       // ms between two, a drag's pace: a radio that dozes between them would show here
const out = document.getElementById("out"), go = document.getElementById("go");
let at = null;          // the stream's { client, open, era }

const stream = new EventSource("/api/studio/live");
stream.addEventListener("state", e => {
  at = JSON.parse(e.data);
  go.disabled = !at.open;
  out.textContent = at.open ? "Ready." : "Studio isn't open on the computer.";
});
stream.addEventListener("change", e => { at.era = JSON.parse(e.data).era; });
stream.onerror = () => { go.disabled = true; out.textContent = "No connection: trying again…"; };

async function once() {
  const from = performance.now();
  const r = await fetch("/api/studio/live", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Companion": "1" },
    body: JSON.stringify({ client: at.client, era: at.era, ops: [] }),
  });
  const got = await r.json();
  if (!r.ok) throw new Error(got.error);
  return performance.now() - from;
}

go.onclick = async () => {
  go.disabled = true;
  const ms = [];
  try {
    for (let i = 0; i < TIMES; i++) {
      ms.push(await once());
      if (i % 10 === 9) out.textContent = `${i + 1} / ${TIMES}`;
      await new Promise(r => setTimeout(r, PAUSE));
    }
    ms.sort((a, b) => a - b);
    const part = p => Math.round(ms[Math.min(ms.length - 1, Math.floor(ms.length * p))]);
    out.textContent = `There and back, ms (${TIMES} times):\nmedian ${part(0.5)}\n95 %   ${part(0.95)}\n99 %   ${part(0.99)}\n`
      + `worst  ${part(1)}\nover 100 ms: ${ms.filter(x => x > 100).length}`;
  } catch (e) {
    out.textContent = "It stopped: " + e.message;
  }
  go.disabled = !at.open;
};

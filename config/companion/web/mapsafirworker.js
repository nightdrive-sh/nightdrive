// Reads Fintraffic's answers off the page's own thread (#6021): 41 MB of JSON would hold the map still for a while. The worker is
// mapsafir.js itself, as a blob: like the map's own (mapsmap.js), and goes with its memory once it has answered.
export async function distilled(given) {
  const text = await (await fetch("/mapsafir.js")).text(), url = URL.createObjectURL(new Blob([text], { type: "text/javascript" }));
  const worker = new Worker(url, { type: "module" });
  try {
    return await new Promise((yes, no) => {
      worker.onmessage = e => yes(e.data);
      worker.onerror = () => no(new Error("The charging data couldn't be read."));
      worker.postMessage(given, Object.values(given));
    });
  } finally {
    worker.terminate();
    URL.revokeObjectURL(url);
  }
}

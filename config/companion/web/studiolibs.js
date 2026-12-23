// Studio's own code, shared with the page (lib/sharedjs.py, #5727): its knobs' names, words, ranges and curves and its
// presets, so the iPad says and draws a sound as the window does. null where they aren't (a copy of Companion without
// the repo beside it): there is no Control then.
const FILES = { Rows: "synthrows", Steps: "wavesteps", Scope: "scope", Handles: "curvehandles", Presets: "presets",
                Fm: "fm_presets", Sampled: "sampled", Words: "knobwords", Effects: "effects", Mix: "mix" };

export const libs = await Promise.all(Object.entries(FILES).map(async ([name, file]) => [name, await import(`./shared/${file}.js`)]))
  .then(Object.fromEntries).catch(() => null);

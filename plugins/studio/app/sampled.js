.pragma library

// A recorded-instrument track's words: General MIDI's sixteen families of eight, in its order (SoundPicker.qml), and
// what its six knobs rest at (SoundKnobs.qml), in the order a MIDI keyboard's first six turn them. Read by the iPad's
// control surface too (Companion's lib/sharedjs.py, #5727).

const FAMILIES = ["Piano", "Chromatic", "Organ", "Guitar", "Bass", "Strings", "Ensemble", "Brass",
                  "Reed", "Pipe", "Synth Lead", "Synth Pad", "Synth FX", "Ethnic", "Percussive", "Effects"]
const EACH = 8                  // instruments in a family

// The engine's defaults (project.rs SoundParams): the instrument as the SoundFont plays it
const DEFAULTS = { bright: 1, resonance: 0, attack: 0, release: 0, drive: 0, tune: 0.5 }

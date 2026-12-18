// A drum track's pieces (#5431): each sound of its kit (the kick, the snare, a hat …) with a level and a place of its
// own, set on the Mixer page's columns under the track's. The kit plays them before the track's effects, so an export
// sounds as the window does. A kit whose pieces are all at 0 dB and centred plays exactly as before them, to the bit.
use crate::dsp::pan_gains;
use crate::project::{Kind, Track};

/// A piece's Volume, in dB, as far as it goes either way (app/pieces.js has the same). Up only to +4: a SoundFont kit's
/// channel goes no higher (sampled_pieces.rs), and a drum machine's piece goes as far, so a kit changed sounds alike.
pub const MIN_DB: f32 = -30.0;
pub const MAX_DB: f32 = 4.0;

/// Every key's level and place: what the instrument reads (Instrument::set_pieces). Fixed size, so the audio thread
/// swaps it in with a track's mix without allocating.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Pieces {
    /// Each key's gain, as a factor (1: as the kit has it)
    pub gain: [f32; 128],
    /// Each key's pan, −1 (left) to 1 (right)
    pub pan: [f32; 128],
}

impl Default for Pieces {
    fn default() -> Self {
        Pieces { gain: [1.0; 128], pan: [0.0; 128] }
    }
}

/// A piece's Volume in dB as a gain, within the knob's range
pub fn db_gain(db: f32) -> f32 {
    10f32.powf(db.clamp(MIN_DB, MAX_DB) / 20.0)
}

impl Pieces {
    /// A track's pieces as the song has them: none but a drum track's, and a key out of range or a value that isn't a
    /// number (a song edited by hand) left as the kit has it
    pub fn of(t: &Track) -> Self {
        let mut out = Pieces::default();
        if t.kind != Kind::Drums {
            return out;
        }
        for p in t.pieces.iter().filter(|p| p.key < 128) {
            if p.gain.is_finite() {
                out.gain[p.key as usize] = db_gain(p.gain);
            }
            if p.pan.is_finite() {
                out.pan[p.key as usize] = p.pan.clamp(-1.0, 1.0);
            }
        }
        out
    }

    /// Whether key is as the kit has it
    pub fn plain(&self, key: u8) -> bool {
        let k = key as usize & 127;
        self.gain[k] == 1.0 && self.pan[k] == 0.0
    }

    /// Every key as the kit has it
    pub fn flat(&self) -> bool {
        (0..128).all(|k| self.plain(k))
    }

    /// A mono sound's left and right gains for key: its gain on both sides in the middle, and to a side with the track
    /// pan's law (mix_glide.rs), as loud in all as in the middle
    pub fn sides(&self, key: u8) -> [f32; 2] {
        let k = key as usize & 127;
        let g = self.gain[k];
        if self.pan[k] == 0.0 {
            return [g, g];
        }
        let (l, r) = pan_gains(self.pan[k]);
        let g = g * std::f32::consts::SQRT_2;
        [g * l, g * r]
    }
}

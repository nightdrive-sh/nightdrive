// An audio track's sound (#5318): its clips, pieces of recorded WAV files, played where they sit on the timeline. The
// files are read on the control side (ClipCache), once each, and shared with the audio thread, which only reads them.
// A clip plays at its file's own speed whatever the tempo; at the output's rate it plays its samples as they are (no
// filter between the take and the mix), and at another a cubic interpolation converts it, once, as it plays.
use crate::instrument::Instrument;
use crate::project::Clip;
use crate::wav::{self, Audio};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;

/// A short fade where a clip starts or ends with silence after it (not where the next piece of the same take goes on),
/// so a cut through a loud sample doesn't click
pub const FADE_SECS: f64 = 0.002;
/// A clip's gain in dB is kept within these (#5319; app/clips.js has the same): far enough down to be gone in a mix, and
/// up enough to bring a quiet take to full level
pub const GAIN_MIN_DB: f64 = -60.0;
pub const GAIN_MAX_DB: f64 = 24.0;

/// A clip's gain in dB as a factor; one that isn't a number is 0 dB
pub fn gain_of(db: f64) -> f32 {
    if !db.is_finite() {
        return 1.0;
    }
    10f64.powf(db.clamp(GAIN_MIN_DB, GAIN_MAX_DB) / 20.0) as f32
}

pub struct ClipPlay {
    pub audio: Arc<Audio>,
    /// In beats
    pub start: f64,
    /// Into the file and how long, in seconds
    pub offset: f64,
    pub len: f64,
    pub fade_in: bool,
    pub fade_out: bool,
    /// Its gain as a factor (#5319), and the one the last sample it played had: it glides there as the track's mix
    /// levels do (mix_glide.rs), so a handle dragged while it plays doesn't crackle. Engine::update carries `now` over
    /// from the clip it replaces.
    pub gain: f32,
    pub now: f32,
}

impl ClipPlay {
    /// The same clip as `old`, changed only in its gain or fades: where the level it was at is carried over from
    pub fn same_place(&self, old: &ClipPlay) -> bool {
        Arc::ptr_eq(&self.audio, &old.audio) && self.start == old.start && self.offset == old.offset
    }
}

/// An audio track's instrument: it plays no notes, its clips are its sound (Engine::chunk adds them)
pub struct Silent;

impl Instrument for Silent {
    fn note_on(&mut self, _key: u8, _vel: u8) {}
    fn note_off(&mut self, _key: u8) {}
    fn all_off(&mut self, _hard: bool) {}
    fn render(&mut self, l: &mut [f32], r: &mut [f32]) {
        l.fill(0.0);
        r.fill(0.0);
    }
}

/// Adds the clips heard over l and r's frames: the first frame at `beat`, each one `per_sample` beats on, the song at
/// `bps` beats a second, the output at `sr`. A clip's gain glides `coef` of the way to its target each sample it plays
/// (MixGlide::coef); one not heard in this stretch is put on it, so it doesn't glide in from an old level later.
#[allow(clippy::too_many_arguments)]
pub fn render(
    clips: &mut [ClipPlay],
    beat: f64,
    per_sample: f64,
    bps: f64,
    sr: f32,
    coef: f32,
    l: &mut [f32],
    r: &mut [f32],
) {
    let n = l.len();
    for c in clips.iter_mut() {
        let end = c.start + c.len * bps;
        if end <= beat || c.start >= beat + n as f64 * per_sample || c.len <= 0.0 {
            c.now = c.gain;
            continue;
        }
        let rate = c.audio.rate as f64;
        let exact = c.audio.rate as f32 == sr;
        let first = (((c.start - beat) / per_sample).ceil().max(0.0) as usize).min(n);
        let last = (((end - beat) / per_sample).ceil().max(0.0) as usize).min(n);
        let right = c.audio.right.as_deref().unwrap_or(&c.audio.left);
        for i in first..last {
            let t = (beat + i as f64 * per_sample - c.start) / bps;
            let pos = (c.offset + t) * rate;
            let (a, b) = if exact {
                let k = pos.round() as usize;
                (c.audio.left.get(k).copied().unwrap_or(0.0), right.get(k).copied().unwrap_or(0.0))
            } else {
                (cubic(&c.audio.left, pos), cubic(right, pos))
            };
            let mut g = 1.0;
            if c.fade_in && t < FADE_SECS {
                g = (t / FADE_SECS).max(0.0);
            }
            if c.fade_out && c.len - t < FADE_SECS {
                g *= ((c.len - t) / FADE_SECS).max(0.0);
            }
            if c.now != c.gain {
                let d = c.gain - c.now;
                let next = c.now + d * coef;
                // Snapped once too close to change (MixGlide::step's reason)
                c.now = if d.abs() < 1e-6 || next == c.now { c.gain } else { next };
            }
            let g = g as f32 * c.now;
            l[i] += a * g;
            r[i] += b * g;
        }
    }
}

/// A sample between samples, by Catmull-Rom: what a file of another rate than the output's plays
fn cubic(x: &[f32], pos: f64) -> f32 {
    if pos < 0.0 {
        return 0.0;
    }
    let i = pos.floor() as isize;
    let f = (pos - i as f64) as f32;
    let at = |k: isize| if k < 0 { 0.0 } else { x.get(k as usize).copied().unwrap_or(0.0) };
    let (p0, p1, p2, p3) = (at(i - 1), at(i), at(i + 1), at(i + 2));
    p1 + 0.5 * f * (p2 - p0 + f * (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3 + f * (3.0 * (p1 - p2) + p3 - p0)))
}

/// The recorded files, read once each on the control side and kept while a song uses them. A file name is relative to
/// the songs' folder (`dir`), as the song has it.
#[derive(Default)]
pub struct ClipCache {
    pub dir: PathBuf,
    files: HashMap<PathBuf, Arc<Audio>>,
    /// Files that couldn't be read, said once each
    missing: HashMap<PathBuf, String>,
}

impl ClipCache {
    pub fn path(&self, file: &str) -> PathBuf {
        let p = Path::new(file);
        if p.is_absolute() {
            p.to_path_buf()
        } else {
            self.dir.join(p)
        }
    }

    fn audio(&mut self, file: &str) -> Option<Arc<Audio>> {
        let path = self.path(file);
        if let Some(a) = self.files.get(&path) {
            return Some(a.clone());
        }
        match wav::read(&path) {
            Ok(a) => {
                self.missing.remove(&path);
                let a = Arc::new(a);
                self.files.insert(path, a.clone());
                Some(a)
            }
            Err(e) => {
                if self.missing.insert(path.clone(), e.clone()).is_none() {
                    eprintln!("nightstudio-engine: {}: {e}", path.display());
                }
                None
            }
        }
    }

    /// A file just recorded (or written again): read anew when next used
    pub fn forget(&mut self, path: &Path) {
        self.files.remove(path);
        self.missing.remove(path);
    }

    /// Only the files these clips use stay: a song closed or a clip deleted lets its file's samples go
    pub fn keep_only<'a>(&mut self, clips: impl Iterator<Item = &'a Clip>) {
        let used: std::collections::HashSet<PathBuf> = clips.map(|c| self.path(&c.file)).collect();
        self.files.retain(|p, _| used.contains(p));
    }

    /// A track's clips as the audio thread plays them, at `bps` beats a second; a clip whose file can't be read is left
    /// out (said once). A clip's edge fades only where the take doesn't go on in the next clip (a split), so a clip
    /// split in two plays as it did whole.
    pub fn plays(&mut self, clips: &[Clip], bps: f64) -> Vec<ClipPlay> {
        // Two pieces at different gains aren't one sound going on: each fades its edge, so the step isn't a click
        let joined = |a: &Clip, b: &Clip| {
            a.file == b.file
                && a.gain == b.gain
                && (a.start + a.len * bps - b.start).abs() < 1e-6
                && (a.offset + a.len - b.offset).abs() < 1e-6
        };
        clips
            .iter()
            .filter_map(|c| {
                let audio = self.audio(&c.file)?;
                Some(ClipPlay {
                    audio,
                    start: c.start,
                    offset: c.offset.max(0.0),
                    len: c.len.max(0.0),
                    fade_in: !clips.iter().any(|o| joined(o, c)),
                    fade_out: !clips.iter().any(|o| joined(c, o)),
                    gain: gain_of(c.gain),
                    now: gain_of(c.gain),
                })
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn audio(rate: u32, left: Vec<f32>) -> Arc<Audio> {
        Arc::new(Audio { rate, left, right: None })
    }

    fn play(clips: &mut [ClipPlay], beat: f64, n: usize) -> Vec<f32> {
        // 120 bpm at 48 kHz
        let (bps, sr) = (2.0, 48000.0f32);
        let (mut l, mut r) = (vec![0f32; n], vec![0f32; n]);
        render(clips, beat, bps / sr as f64, bps, sr, crate::mix_glide::MixGlide::coef(sr), &mut l, &mut r);
        assert_eq!(l, r, "a mono file plays on both sides");
        l
    }

    #[test]
    fn a_clip_plays_its_samples_as_they_are_where_it_starts() {
        let a = audio(48000, (0..48000).map(|i| (i % 100) as f32 / 100.0).collect());
        // At beat 1, from 0.5 s into the file
        let c = ClipPlay { audio: a, start: 1.0, offset: 0.5, len: 0.25, fade_in: false, fade_out: false, gain: 1.0, now: 1.0 };
        let out = play(&mut [c], 0.0, 48000);
        // Beat 1 is 0.5 s in: frame 24000 plays the file's 24000th sample, unfiltered
        assert!(out[..24000].iter().all(|v| *v == 0.0));
        assert_eq!(out[24000], (24000 % 100) as f32 / 100.0);
        assert_eq!(out[24037], (24037 % 100) as f32 / 100.0);
        // 0.25 s long: silent again from frame 36000
        assert_ne!(out[35999], 0.0);
        assert!(out[36000..].iter().all(|v| *v == 0.0));
    }

    #[test]
    fn a_file_of_another_rate_plays_at_its_own_speed() {
        // A 1 kHz sine at 44.1 kHz, heard at 48 kHz: still 1 kHz, a period every 48 output frames
        let a = audio(44100, (0..44100).map(|i| (i as f32 / 44.1 * std::f32::consts::TAU).sin()).collect());
        let c = ClipPlay { audio: a, start: 0.0, offset: 0.0, len: 1.0, fade_in: false, fade_out: false, gain: 1.0, now: 1.0 };
        let out = play(&mut [c], 0.0, 4800);
        let expect = |i: usize| (i as f32 / 48.0 * std::f32::consts::TAU).sin();
        assert!((100..4700).all(|i| (out[i] - expect(i)).abs() < 2e-3));
    }

    #[test]
    fn an_edge_fades_only_where_nothing_goes_on() {
        let a = audio(48000, vec![1.0; 48000]);
        let mut c = ClipPlay { audio: a, start: 0.0, offset: 0.0, len: 0.5, fade_in: true, fade_out: false, gain: 1.0, now: 1.0 };
        let out = play(std::slice::from_mut(&mut c), 0.0, 1000);
        assert_eq!(out[0], 0.0);
        assert!(out[48] > 0.45 && out[48] < 0.55, "{}", out[48]);
        assert_eq!(out[96], 1.0);
        c.fade_in = false;
        assert_eq!(play(&mut [c], 0.0, 10)[0], 1.0);
    }

    #[test]
    fn a_clips_gain_scales_it_and_a_new_one_glides_there() {
        let a = audio(48000, vec![0.5; 48000]);
        let mut c = ClipPlay { audio: a, start: 0.0, offset: 0.0, len: 1.0, fade_in: false, fade_out: false, gain: 0.0, now: 0.0 };
        c.gain = gain_of(-6.0);
        c.now = c.gain;
        let out = play(std::slice::from_mut(&mut c), 0.0, 100);
        assert!((out[50] - 0.5 * 0.501_187).abs() < 1e-5, "{}", out[50]);
        // Raised by 12 dB while it plays: no step between two samples is bigger than a glide's, and it gets there
        c.gain = gain_of(6.0);
        let out = play(std::slice::from_mut(&mut c), 0.0, 4800);
        let worst = out.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0f32, f32::max);
        assert!(worst < 0.01, "a step of {worst}");
        assert!(out[0] < 0.27, "{}", out[0]);
        assert!((out[4799] - 0.5 * 1.995_262).abs() < 1e-4, "{}", out[4799]);
        assert_eq!(c.now, c.gain);
    }

    #[test]
    fn a_gain_out_of_range_or_not_a_number_is_kept_sane() {
        assert_eq!(gain_of(0.0), 1.0);
        assert_eq!(gain_of(f64::NAN), 1.0);
        assert_eq!(gain_of(100.0), gain_of(GAIN_MAX_DB));
        assert_eq!(gain_of(-1000.0), gain_of(GAIN_MIN_DB));
    }
}

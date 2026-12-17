// Where the song is heard, on one clock that the output and the input share (#5318). A take lands where it was played:
// a singer sings along to what the speakers play, so a sample the input captured at some moment belongs to the beat
// the speakers were playing at that moment. The output says, each time it renders, when its first sample will be heard
// (now plus the output's latency, as the sound card reports it) and at which beat; the input says when each of its
// samples was captured (now less its latency). Both on the process's monotonic clock, which is the same for both
// threads; cpal's and ALSA's stream timestamps each start from their own stream, so only their latencies are used.
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::OnceLock;
use std::time::Instant;

/// Nanoseconds on the process's monotonic clock
pub fn now_ns() -> u64 {
    static BASE: OnceLock<Instant> = OnceLock::new();
    BASE.get_or_init(Instant::now).elapsed().as_nanos() as u64
}

/// The output's latest word: at `at_ns` the speakers play `beat`, moving `bps` beats a second (0: stopped). One
/// writer (the audio thread), any number of readers; a sequence number makes a read that raced a write try again.
#[derive(Default)]
pub struct Clock {
    seq: AtomicU64,
    at_ns: AtomicU64,
    beat: AtomicU64,
    bps: AtomicU64,
    from_ns: AtomicU64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Reading {
    pub at_ns: u64,
    pub beat: f64,
    /// Beats a second, 0 when stopped
    pub bps: f64,
    /// When the stretch of the song heard now began (a play, or the loop coming round): what was captured before it
    /// doesn't start a take
    pub from_ns: u64,
}

impl Reading {
    pub fn playing(&self) -> bool {
        self.bps > 0.0
    }
    /// The beat heard at another moment, as the song moves on (or stays, stopped) from this reading
    pub fn beat_at(&self, ns: u64) -> f64 {
        self.beat + (ns as f64 - self.at_ns as f64) * 1e-9 * self.bps
    }
}

impl Clock {
    /// `from_ns`: the moment the song began to be heard this time it plays
    pub fn publish(&self, at_ns: u64, beat: f64, bps: f64, from_ns: u64) {
        let s = self.seq.load(Ordering::Relaxed);
        self.seq.store(s + 1, Ordering::Relaxed);
        std::sync::atomic::fence(Ordering::Release);
        self.at_ns.store(at_ns, Ordering::Relaxed);
        self.from_ns.store(from_ns, Ordering::Relaxed);
        self.beat.store(beat.to_bits(), Ordering::Relaxed);
        self.bps.store(bps.to_bits(), Ordering::Relaxed);
        self.seq.store(s + 2, Ordering::Release);
    }

    /// None until the output has said anything
    pub fn read(&self) -> Option<Reading> {
        loop {
            let s1 = self.seq.load(Ordering::Acquire);
            if s1 == 0 {
                return None;
            }
            if s1 % 2 == 1 {
                std::hint::spin_loop();
                continue;
            }
            let at_ns = self.at_ns.load(Ordering::Relaxed);
            let beat = f64::from_bits(self.beat.load(Ordering::Relaxed));
            let bps = f64::from_bits(self.bps.load(Ordering::Relaxed));
            let from_ns = self.from_ns.load(Ordering::Relaxed);
            std::sync::atomic::fence(Ordering::Acquire);
            if self.seq.load(Ordering::Relaxed) == s1 {
                return Some(Reading { at_ns, beat, bps, from_ns });
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_beat_is_found_for_any_moment() {
        let c = Clock::default();
        assert_eq!(c.read(), None);
        // 120 bpm: two beats a second; the speakers play beat 4 at 1 s
        c.publish(1_000_000_000, 4.0, 2.0, 0);
        let r = c.read().unwrap();
        assert!(r.playing());
        assert!((r.beat_at(1_250_000_000) - 4.5).abs() < 1e-9);
        assert!((r.beat_at(900_000_000) - 3.8).abs() < 1e-9);
    }
}

// The audio thread's health (#5317): each callback timed against its buffer's time, and the output's errors, counted
// where the audio thread can without waiting or allocating; `stats` reads them, and the watchdog starts the engine
// again when the callbacks stop (a sound card gone, PipeWire restarted), which would otherwise leave it silent for good.
use crate::rt::Request;
use serde_json::{json, Value};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Callbacks that haven't come for this long: the output has stopped. A sound card asks every ~5 ms (audio.rs).
pub const STALL: Duration = Duration::from_secs(3);
/// The first callback is given longer: a Bluetooth sink, say, may take a while to wake
pub const FIRST: Duration = Duration::from_secs(10);

/// Counted since the output opened
#[derive(Default)]
pub struct Health {
    pub callbacks: AtomicU64,
    pub frames: AtomicU64,
    /// Time spent rendering, in all
    pub busy_ns: AtomicU64,
    /// The longest callback since `stats` last asked (it swaps it to 0)
    pub worst_ns: AtomicU64,
    /// Callbacks that took longer than their buffer lasts: each an underrun (a click or a gap) on a sound card
    pub over: AtomicU64,
    /// The stream's errors (cpal's error callback): a device gone, a broken pipe
    pub errors: AtomicU64,
    /// The audio thread's real-time priority, asked for once it has run (rt.rs, #5324)
    pub rt: Arc<Request>,
}

impl Health {
    /// One callback of `frames` at `rate`, rendered by f, timed
    #[inline]
    pub fn timed(&self, frames: usize, rate: f32, f: impl FnOnce()) {
        self.rt.here();
        let t0 = Instant::now();
        f();
        let ns = t0.elapsed().as_nanos() as u64;
        self.callbacks.fetch_add(1, Ordering::Relaxed);
        self.frames.fetch_add(frames as u64, Ordering::Relaxed);
        self.busy_ns.fetch_add(ns, Ordering::Relaxed);
        self.worst_ns.fetch_max(ns, Ordering::Relaxed);
        if ns as f64 > frames as f64 / rate as f64 * 1e9 {
            self.over.fetch_add(1, Ordering::Relaxed);
        }
    }

    /// The `stats` event's numbers (docs/protocol.md): load is the share of the buffers' time spent rendering
    pub fn json(&self, rate: f32) -> Value {
        let get = |a: &AtomicU64| a.load(Ordering::Relaxed);
        let (callbacks, frames, busy) = (get(&self.callbacks), get(&self.frames), get(&self.busy_ns));
        let played_ns = frames as f64 / rate.max(1.0) as f64 * 1e9;
        json!({
            "callbacks": callbacks,
            "frames": frames,
            "avgUs": if callbacks > 0 { busy as f64 / callbacks as f64 / 1e3 } else { 0.0 },
            "worstUs": self.worst_ns.swap(0, Ordering::Relaxed) as f64 / 1e3,
            "load": if played_ns > 0.0 { busy as f64 / played_ns } else { 0.0 },
            "over": get(&self.over),
            "errors": get(&self.errors),
            "realtime": self.rt.priority.load(Ordering::Relaxed),
        })
    }
}

/// Watches the callbacks' count: stalled once it hasn't moved for STALL
pub struct Watchdog {
    last: u64,
    since: Instant,
}

impl Watchdog {
    pub fn new(now: Instant) -> Self {
        Watchdog { last: 0, since: now }
    }

    /// The count as it is now: true when it hasn't moved since STALL ago. Instant doesn't run while the machine
    /// sleeps, so a resume doesn't look like a stall.
    pub fn stalled(&mut self, callbacks: u64, now: Instant) -> bool {
        if callbacks != self.last {
            self.last = callbacks;
            self.since = now;
            return false;
        }
        now.duration_since(self.since) >= if callbacks == 0 { FIRST } else { STALL }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stall_is_callbacks_that_stopped_for_three_seconds() {
        let t0 = Instant::now();
        let mut w = Watchdog::new(t0);
        let at = |ms: u64| t0 + Duration::from_millis(ms);
        // None yet: the first is given ten seconds
        assert!(!w.stalled(0, at(5000)));
        assert!(w.stalled(0, at(10_000)));
        let mut w = Watchdog::new(t0);
        // Coming as they should: never
        for (i, ms) in (0..100).step_by(33).enumerate() {
            assert!(!w.stalled(i as u64 * 7 + 1, at(ms)));
        }
        let last = 15 * 7 + 1;
        assert!(!w.stalled(last, at(500)));
        assert!(!w.stalled(last, at(3000)), "under three seconds since they stopped");
        assert!(w.stalled(last, at(3600)));
        // Going again: the clock starts over
        assert!(!w.stalled(last + 1, at(3700)));
        assert!(!w.stalled(last + 1, at(5000)));
    }

    #[test]
    fn a_callback_over_its_buffers_time_is_counted() {
        let h = Health::default();
        h.timed(256, 48000.0, || {});
        h.timed(48, 48000.0, || std::thread::sleep(Duration::from_millis(3)));
        let s = h.json(48000.0);
        assert_eq!((s["callbacks"].as_u64(), s["frames"].as_u64(), s["over"].as_u64()), (Some(2), Some(304), Some(1)));
        assert!(s["worstUs"].as_f64().unwrap() >= 3000.0);
        // Asked again: the worst since then
        assert!(h.json(48000.0)["worstUs"].as_f64().unwrap() < 1.0);
    }
}

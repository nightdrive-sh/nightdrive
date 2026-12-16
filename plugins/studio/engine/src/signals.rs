// The engine stopped by a signal (SIGTERM from Quickshell tearing the window down, SIGHUP as the session ends, Ctrl+C)
// still takes a Launchkey out of DAW mode (midi::release) before it goes, as a quit or a closed stdin does (#5288).
// A signal handler may do almost nothing safely, so it only notes the signal and a thread does the rest. SIGKILL and a
// crash can't be caught: then the keyboard stays in DAW mode until it is unplugged or Studio opens and closes again.
use std::sync::atomic::{AtomicI32, Ordering};
use std::thread;
use std::time::Duration;

const SIGHUP: i32 = 1;
const SIGINT: i32 = 2;
const SIGTERM: i32 = 15;
const POLL: Duration = Duration::from_millis(50);

static CAUGHT: AtomicI32 = AtomicI32::new(0);

extern "C" {
    fn signal(signum: i32, handler: extern "C" fn(i32)) -> usize;
}

extern "C" fn note(sig: i32) {
    CAUGHT.store(sig, Ordering::SeqCst);
}

/// From here on SIGTERM, SIGHUP and SIGINT run `before_exit` and end the process as the signal would have (128 + it)
pub fn on_exit(before_exit: fn()) {
    for sig in [SIGHUP, SIGINT, SIGTERM] {
        // SAFETY: `note` only stores to an atomic, which is async-signal-safe
        unsafe {
            signal(sig, note);
        }
    }
    thread::spawn(move || loop {
        let sig = CAUGHT.load(Ordering::SeqCst);
        if sig != 0 {
            before_exit();
            std::process::exit(128 + sig);
        }
        thread::sleep(POLL);
    });
}

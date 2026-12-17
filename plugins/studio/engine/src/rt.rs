// The audio thread at real-time priority (#5324): at normal priority any busy process on the same core (a build, a
// browser tab) can hold it off for longer than its buffer lasts, heard as a click. Linux gives SCHED_RR straight to a
// process allowed it (RLIMIT_RTPRIO, `ulimit -r`, which is 0 on a desktop by default); otherwise rtkit grants it, as it
// does PipeWire's own threads, to a process that has capped how long a real-time thread may run without blocking
// (RLIMIT_RTTIME, at most rtkit's RTTimeUSecMax): a thread stuck in a loop is then stopped by the kernel rather than
// freezing the core. The audio thread waits for the sound card between callbacks, so it never comes near the cap; but it
// can stop waiting (a sound card gone makes cpal's ALSA thread poll in a loop, a song too heavy for the CPU leaves it
// always behind), and at the hard limit the kernel kills the whole engine, an export under way with it. So the soft
// limit is half the hard one, and its SIGXCPU puts the thread back at normal priority: it plays on as it did before
// #5324, the watchdog (serve.rs) starts the engine again for a sound card gone, and `stats` says `realtime` 0.
//
// The callback can't ask itself (rtkit is a D-Bus call, through `busctl`, which spawns and waits): it only says which
// thread it is, once, and a helper thread asks for it. A machine without rtkit plays on at normal priority, said once
// on stderr (the window logs it) and in `stats` (`realtime`: 0).
use std::process::Command;
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Below PipeWire's own threads (rtkit gives them its most, 20 on Fedora): the graph that takes our samples to the
/// sound card comes first
pub const PRIORITY: i32 = 10;
/// How long the helper waits for the first callback to say its thread (a Bluetooth sink may take a while to wake)
const WAIT: Duration = Duration::from_secs(10);
/// rtkit's own defaults, should its properties not be readable
const RTKIT_MAX_PRIORITY: i32 = 20;
const RTKIT_RTTIME_USEC: u64 = 200_000;

/// The thread made real-time, for the SIGXCPU handler, and whether it has put it back
static RT_TID: AtomicI32 = AtomicI32::new(0);
static DEMOTED: AtomicBool = AtomicBool::new(false);
/// RLIMIT_RTTIME has been capped (cap_rttime): recap() keeps its soft limit under the hard one
static CAPPED: AtomicBool = AtomicBool::new(false);

/// The audio thread's id, set once by its first callback (0: not yet), and the outcome: -1 still asking, 0 normal
/// priority, else the real-time priority it runs at
pub struct Request {
    tid: AtomicI32,
    pub priority: AtomicI32,
}

impl Default for Request {
    fn default() -> Self {
        Request { tid: AtomicI32::new(0), priority: AtomicI32::new(-1) }
    }
}

impl Request {
    /// From the audio thread, on each callback: a load and, the first time, a syscall; nothing that waits
    #[inline]
    pub fn here(&self) {
        if self.tid.load(Ordering::Relaxed) == 0 {
            // SAFETY: gettid has no preconditions
            self.tid.store(unsafe { libc::gettid() }, Ordering::Relaxed);
        }
    }

    /// The priority it runs at now: 0 once SIGXCPU has put it back
    pub fn priority(&self) -> i32 {
        if DEMOTED.load(Ordering::Relaxed) {
            0
        } else {
            self.priority.load(Ordering::Relaxed)
        }
    }
}

/// Off with STUDIO_RT=0. The null output (a test window, bench --live) asks only with STUDIO_RT=1, so a test never
/// reaches the system bus, and a measurement can compare the two.
pub fn wanted(null_output: bool) -> bool {
    match std::env::var("STUDIO_RT").as_deref() {
        Ok("0") => false,
        Ok("1") => true,
        _ => !null_output,
    }
}

/// Real-time priority asked for the output's audio thread, where wanted; else it is said to play at normal priority
pub fn start(req: Arc<Request>, null_output: bool) {
    if wanted(null_output) {
        promote_when_ready(req);
    } else {
        req.priority.store(0, Ordering::Relaxed);
    }
}

/// A helper thread that waits for the audio thread's id and asks for real-time priority for it
fn promote_when_ready(req: Arc<Request>) {
    std::thread::spawn(move || {
        let t0 = Instant::now();
        let tid = loop {
            let tid = req.tid.load(Ordering::Relaxed);
            if tid != 0 {
                break tid;
            }
            if t0.elapsed() > WAIT {
                return;
            }
            std::thread::sleep(Duration::from_millis(20));
        };
        match promote(tid) {
            Ok(p) => req.priority.store(p, Ordering::Relaxed),
            Err(e) => {
                req.priority.store(0, Ordering::Relaxed);
                eprintln!("nightstudio-engine: the audio thread plays at normal priority: {e}");
                return;
            }
        }
        // Said once on stderr should it be put back (the handler itself may not print). Meanwhile the soft limit is
        // kept under the hard one: another PipeWire context opened in this process (an input armed) loads
        // libpipewire-module-rt, which sets both to rtkit's most (review)
        while !DEMOTED.load(Ordering::Relaxed) {
            std::thread::sleep(Duration::from_secs(1));
            recap();
        }
        eprintln!("nightstudio-engine: the audio thread ran without a pause too long: back at normal priority");
    });
}

/// SCHED_RR for thread `tid` of this process: directly where the process may, else through rtkit
fn promote(tid: i32) -> Result<i32, String> {
    RT_TID.store(tid, Ordering::Relaxed);
    on_xcpu_demote()?;
    // Capped on either way: SIGXCPU is what puts a thread that stopped waiting back
    cap_rttime(RTKIT_RTTIME_USEC)?;
    if set_rr(tid, PRIORITY).is_ok() {
        return Ok(PRIORITY);
    }
    let max = rtkit_property("MaxRealtimePriority").and_then(|v| v.parse().ok()).unwrap_or(RTKIT_MAX_PRIORITY);
    let usec = rtkit_property("RTTimeUSecMax").and_then(|v| v.parse().ok()).unwrap_or(RTKIT_RTTIME_USEC);
    let prio = PRIORITY.min(max);
    if prio < 1 {
        return Err("rtkit allows no real-time priority".into());
    }
    cap_rttime(usec)?;
    let pid = std::process::id().to_string();
    let out = Command::new("busctl")
        .args(["--system", "call", "org.freedesktop.RealtimeKit1", "/org/freedesktop/RealtimeKit1"])
        .args(["org.freedesktop.RealtimeKit1", "MakeThreadRealtimeWithPID", "ttu", &pid, &tid.to_string()])
        .arg(prio.to_string())
        .output()
        .map_err(|e| format!("busctl: {e}"))?;
    if !out.status.success() {
        return Err(format!("rtkit: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    Ok(prio)
}

fn set_rr(tid: i32, prio: i32) -> Result<(), i32> {
    let param = libc::sched_param { sched_priority: prio };
    // SAFETY: a plain syscall on a thread of this process; param outlives it. RESET_ON_FORK: a process the engine
    // starts (pactl, busctl) doesn't inherit it.
    let r = unsafe { libc::sched_setscheduler(tid, libc::SCHED_RR | libc::SCHED_RESET_ON_FORK, &param) };
    if r == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error().raw_os_error().unwrap_or(0))
    }
}

/// SIGXCPU (RLIMIT_RTTIME's soft limit reached) puts the real-time thread back at normal priority, rather than end the
/// engine as its default action would
fn on_xcpu_demote() -> Result<(), String> {
    extern "C" fn demote(_: libc::c_int) {
        let tid = RT_TID.load(Ordering::Relaxed);
        if tid != 0 {
            let param = libc::sched_param { sched_priority: 0 };
            // RESET_ON_FORK kept: rtkit sets it, and only a privileged process may clear it (EPERM otherwise).
            // SAFETY: a syscall, safe in a signal handler; param lives on the handler's stack through it
            let r = unsafe { libc::sched_setscheduler(tid, libc::SCHED_OTHER | libc::SCHED_RESET_ON_FORK, &param) };
            if r == 0 {
                DEMOTED.store(true, Ordering::Relaxed);
            }
        }
    }
    // SAFETY: a zeroed sigaction is valid; the handler only uses atomics and a syscall
    let mut sa: libc::sigaction = unsafe { std::mem::zeroed() };
    sa.sa_sigaction = demote as extern "C" fn(libc::c_int) as libc::sighandler_t;
    sa.sa_flags = libc::SA_RESTART;
    // SAFETY: sa is filled in; the old action isn't wanted
    if unsafe { libc::sigaction(libc::SIGXCPU, &sa, std::ptr::null_mut()) } != 0 {
        return Err(format!("sigaction SIGXCPU: {}", std::io::Error::last_os_error()));
    }
    Ok(())
}

/// RLIMIT_RTTIME at most `usec` hard and half that soft, as rtkit asks before it grants anything (hard at most its
/// RTTimeUSecMax); a lower one is kept. The soft limit's SIGXCPU comes first and puts the thread back (on_xcpu_demote).
fn cap_rttime(usec: u64) -> Result<(), String> {
    let mut lim = libc::rlimit { rlim_cur: 0, rlim_max: 0 };
    // SAFETY: lim is a valid rlimit to fill
    if unsafe { libc::getrlimit(libc::RLIMIT_RTTIME, &mut lim) } != 0 {
        return Err("getrlimit failed".into());
    }
    let (cur, max) = capped(lim.rlim_cur, lim.rlim_max, usec as libc::rlim_t);
    let lim = libc::rlimit { rlim_cur: cur.min(max / 2), rlim_max: max };
    // SAFETY: as above; lowering a limit needs no privilege
    if unsafe { libc::setrlimit(libc::RLIMIT_RTTIME, &lim) } != 0 {
        return Err(format!("setrlimit RLIMIT_RTTIME: {}", std::io::Error::last_os_error()));
    }
    CAPPED.store(true, Ordering::Relaxed);
    Ok(())
}

/// The soft limit back under half the hard one, should something in the process (PipeWire's module-rt) have raised it;
/// nothing before RLIMIT_RTTIME has been capped
pub fn recap() {
    if !CAPPED.load(Ordering::Relaxed) {
        return;
    }
    let mut lim = libc::rlimit { rlim_cur: 0, rlim_max: 0 };
    // SAFETY: lim is a valid rlimit to fill, then a lowered copy of it
    unsafe {
        if libc::getrlimit(libc::RLIMIT_RTTIME, &mut lim) == 0 && lim.rlim_cur > lim.rlim_max / 2 {
            lim.rlim_cur = lim.rlim_max / 2;
            libc::setrlimit(libc::RLIMIT_RTTIME, &lim);
        }
    }
}

/// The soft and hard limits brought down to `cap` (RLIM_INFINITY is the largest value, so min does it)
fn capped(cur: libc::rlim_t, max: libc::rlim_t, cap: libc::rlim_t) -> (libc::rlim_t, libc::rlim_t) {
    let max = max.min(cap);
    (cur.min(max), max)
}

/// One of rtkit's properties as `busctl get-property` prints it ("i 20", "x 200000"): its value
fn rtkit_property(name: &str) -> Option<String> {
    let out = Command::new("busctl")
        .args(["--system", "get-property", "org.freedesktop.RealtimeKit1", "/org/freedesktop/RealtimeKit1"])
        .args(["org.freedesktop.RealtimeKit1", name])
        .output()
        .ok()?;
    out.status.success().then(|| value_of(&String::from_utf8_lossy(&out.stdout)))?
}

fn value_of(busctl: &str) -> Option<String> {
    busctl.split_whitespace().nth(1).map(str::to_string)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sigxcpu_puts_the_thread_back_rather_than_end_the_engine() {
        // A thread at normal priority stands in for the real-time one: SIGXCPU's default action would end this test
        // process; handled, it sets the thread SCHED_OTHER and says so
        let (tx, rx) = std::sync::mpsc::channel();
        let (go, wait) = std::sync::mpsc::channel::<()>();
        let t = std::thread::spawn(move || {
            // With RESET_ON_FORK, as rtkit's threads have it: a handler that tried to clear it would get EPERM
            let param = libc::sched_param { sched_priority: 0 };
            // SAFETY: as Request::here and set_rr
            unsafe { libc::sched_setscheduler(0, libc::SCHED_OTHER | libc::SCHED_RESET_ON_FORK, &param) };
            tx.send(unsafe { libc::gettid() }).unwrap();
            let _ = wait.recv();
        });
        RT_TID.store(rx.recv().unwrap(), Ordering::Relaxed);
        on_xcpu_demote().unwrap();
        // SAFETY: raise has no preconditions
        assert_eq!(unsafe { libc::raise(libc::SIGXCPU) }, 0);
        assert!(DEMOTED.load(Ordering::Relaxed));
        let r = Request::default();
        r.priority.store(PRIORITY, Ordering::Relaxed);
        assert_eq!(r.priority(), 0);
        go.send(()).unwrap();
        t.join().unwrap();
    }

    #[test]
    fn a_soft_limit_raised_by_pipewire_is_brought_down_again() {
        // module-rt sets soft = hard (both rtkit's most) when a context opens; recap puts soft back at half. Only
        // this test process's own limit, which other tests don't read.
        cap_rttime(RTKIT_RTTIME_USEC).unwrap();
        let get = || {
            let mut l = libc::rlimit { rlim_cur: 0, rlim_max: 0 };
            // SAFETY: as cap_rttime
            unsafe { libc::getrlimit(libc::RLIMIT_RTTIME, &mut l) };
            (l.rlim_cur, l.rlim_max)
        };
        // At most rtkit's 200 ms hard (lower where the machine's limit already was), soft half of it
        let (cur, max) = get();
        assert!(max <= 200_000 && cur == max / 2, "{cur} {max}");
        let raised = libc::rlimit { rlim_cur: max, rlim_max: max };
        // SAFETY: raising soft up to hard needs no privilege
        assert_eq!(unsafe { libc::setrlimit(libc::RLIMIT_RTTIME, &raised) }, 0);
        assert_eq!(get(), (max, max));
        recap();
        assert_eq!(get(), (max / 2, max));
    }

    #[test]
    fn busctls_answer_is_read() {
        assert_eq!(value_of("i 20\n").as_deref(), Some("20"));
        assert_eq!(value_of("x 200000\n").as_deref(), Some("200000"));
        assert_eq!(value_of(""), None);
    }

    #[test]
    fn rttime_is_capped_never_raised() {
        let inf = libc::RLIM_INFINITY;
        assert_eq!(capped(inf, inf, 200_000), (200_000, 200_000));
        assert_eq!(capped(50_000, inf, 200_000), (50_000, 200_000));
        assert_eq!(capped(10_000, 20_000, 200_000), (10_000, 20_000));
    }

    #[test]
    fn the_null_output_asks_only_when_told() {
        // The tests run without STUDIO_RT (a test reaching the system bus would be a surprise)
        if std::env::var_os("STUDIO_RT").is_none() {
            assert!(!wanted(true));
            assert!(wanted(false));
        }
    }

    #[test]
    fn the_thread_says_its_id_once() {
        let r = Request::default();
        r.here();
        let tid = r.tid.load(Ordering::Relaxed);
        assert!(tid > 0);
        r.tid.store(tid + 1, Ordering::Relaxed);
        r.here();
        assert_eq!(r.tid.load(Ordering::Relaxed), tid + 1, "said once");
    }
}

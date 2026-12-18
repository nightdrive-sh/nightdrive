// A Komplete Kontrol A-series keyboard found and run over its HID interface (#5416, a49.rs): looked for every couple
// of seconds as MIDI inputs are (plugged in while Studio runs, it works within that), put in host mode, its reports read
// on a thread of its own and handed on as MIDI messages are, and given back as Studio goes (midi::release).
//
// /dev/hidraw is root's unless a udev rule gives it to the user at the desk: Studio's install.sh adds one. Without it
// the keyboard is read only as a MIDI keyboard (keys, wheels, its knobs' CC 14–21), and the log says why once.
//
// An engine kept away from the user's devices (a test window, the tests' and the bench's engines) is told so by
// ALSA_CONFIG_PATH, its empty ALSA (#5294): it doesn't look for the keyboard either. Otherwise it would take the user's
// keyboard from their own Studio, and as it ended give it back to its MIDI mode under that Studio (#5416's review).
use crate::a49::{Panel, Reader, Surface, PRODUCTS, VENDOR};
use crate::midi::MidiEvent;
use std::collections::HashSet;
use std::ffi::OsStr;
use std::fs::{File, OpenOptions};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::mpsc::Sender;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

const HIDRAW: &str = "/sys/class/hidraw";
const RESCAN: Duration = Duration::from_secs(2);
/// The input number its messages come as: none of the MIDI inputs', which count up from 0
pub const PORT: u32 = u32::MAX;

struct Open {
    path: PathBuf,
    surface: Surface<File>,
    /// Which opening this is: a reader of one unplugged before doesn't drop the next
    era: u32,
}

struct Hid {
    open: Option<Open>,
    era: u32,
    /// Studio is quitting: a scan finishing meanwhile mustn't put the keyboard back in host mode
    released: bool,
    /// Devices already said to be unreadable, so the log says it once
    told: Option<HashSet<PathBuf>>,
}

static HID: Mutex<Hid> = Mutex::new(Hid { open: None, era: 0, released: false, told: None });

/// The vendor and product in a hidraw device's uevent ("HID_ID=0003:000017CC:00001740")
pub fn hid_id(uevent: &str) -> Option<(u16, u16)> {
    let id = uevent.lines().find_map(|l| l.strip_prefix("HID_ID="))?;
    let mut parts = id.split(':').skip(1).map(|p| u32::from_str_radix(p, 16).ok());
    Some((parts.next()?? as u16, parts.next()?? as u16))
}

/// The first A-series keyboard's /dev/hidraw, if one is plugged in
fn find() -> Option<PathBuf> {
    let mut names: Vec<_> = std::fs::read_dir(HIDRAW).ok()?.flatten().map(|e| e.file_name()).collect();
    names.sort();
    names.into_iter().find_map(|n| {
        let uevent = std::fs::read_to_string(Path::new(HIDRAW).join(&n).join("device/uevent")).ok()?;
        let (v, p) = hid_id(&uevent)?;
        (v == VENDOR && PRODUCTS.contains(&p)).then(|| Path::new("/dev").join(n))
    })
}

/// Whether this engine may use the keyboard: not with an ALSA of its own (ALSA_CONFIG_PATH set), which only an engine
/// kept away from the user's devices has
pub fn wanted(alsa_config: Option<&OsStr>) -> bool {
    alsa_config.is_none()
}

/// Runs for the life of the engine
pub fn watch(tx: Sender<MidiEvent>) {
    if !wanted(std::env::var_os("ALSA_CONFIG_PATH").as_deref()) {
        return;
    }
    thread::spawn(move || loop {
        if !scan(&tx) {
            return;
        }
        thread::sleep(RESCAN);
    });
}

/// One look: a keyboard found is opened and put in host mode, its reader started. False once Studio is quitting.
fn scan(tx: &Sender<MidiEvent>) -> bool {
    let Ok(mut hid) = HID.lock() else { return false };
    if hid.released {
        return false;
    }
    if hid.open.is_some() {
        return true;
    }
    let Some(path) = find() else { return true };
    let opened = OpenOptions::new().read(true).write(true).open(&path);
    let file = match opened.and_then(|f| f.try_clone().map(|r| (f, r))) {
        Ok(f) => f,
        Err(e) => {
            if hid.told.get_or_insert_with(HashSet::new).insert(path.clone()) {
                eprintln!(
                    "nightstudio-engine: a Komplete Kontrol A keyboard is at {}, but it can't be opened ({e}): its keys \
                     play, but its buttons need the udev rule Studio's install.sh adds",
                    path.display()
                );
            }
            return true;
        }
    };
    let (write, read) = file;
    let Ok(surface) = Surface::start(write) else { return true };
    hid.era = hid.era.wrapping_add(1);
    let era = hid.era;
    hid.open = Some(Open { path, surface, era });
    let tx = tx.clone();
    thread::spawn(move || read_reports(read, tx, era));
    true
}

/// Whether the keyboard opened as `era` is still the one in use: a write that failed (paint) or Studio quitting drops
/// it while its reader still runs on a handle of its own, and the next scan may open it anew with another reader, which
/// would hear every report too (#5416's review)
fn current(era: u32) -> bool {
    HID.lock().is_ok_and(|h| h.open.as_ref().is_some_and(|o| o.era == era))
}

/// The keyboard's reports as MIDI messages, until it is unplugged or no longer the one in use. As it stops, the knobs
/// still touched are let go (#5424's review): the window would ring their controls until Studio restarts, as a reader
/// opened again only says what changed since its own start.
fn read_reports(f: File, tx: Sender<MidiEvent>, era: u32) {
    let mut reader = Reader::default();
    read_until_gone(f, &tx, era, &mut reader);
    for m in reader.let_go() {
        let _ = tx.send(MidiEvent::Msg(PORT, m));
    }
}

fn read_until_gone(mut f: File, tx: &Sender<MidiEvent>, era: u32, reader: &mut Reader) {
    let mut buf = [0u8; 64];
    loop {
        match f.read(&mut buf) {
            Ok(n) if n > 0 => {
                if !current(era) {
                    return;
                }
                for m in reader.parse(&buf[..n]) {
                    if tx.send(MidiEvent::Msg(PORT, m)).is_err() {
                        return;
                    }
                }
            }
            _ => {
                if let Ok(mut hid) = HID.lock() {
                    if hid.open.as_ref().is_some_and(|o| o.era == era) {
                        hid.open = None;
                    }
                }
                return;
            }
        }
    }
}

/// The keyboard's lights and display to this picture; one that can't be written to (unplugged) is forgotten
pub fn paint(p: &Panel) {
    let Ok(mut hid) = HID.lock() else { return };
    if let Some(o) = hid.open.as_mut() {
        if let Err(e) = o.surface.paint(p) {
            eprintln!("nightstudio-engine: {} can't be written to ({e})", o.path.display());
            hid.open = None;
        }
    }
}

/// Studio is quitting: the keyboard dark and in its own mode again. Called before the engine exits (midi::release).
pub fn release() {
    if let Ok(mut hid) = HID.lock() {
        if let Some(mut o) = hid.open.take() {
            o.surface.release();
        }
        hid.released = true;
    }
}

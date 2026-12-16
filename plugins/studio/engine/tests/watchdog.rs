// The engine as the window runs it, whose sound output stops (#5317): its callbacks stop (STUDIO_AUDIO_STALL on the null
// output, as a sound card's do when it goes away or PipeWire restarts) while a song plays. It must say so and exit
// within a few seconds, so the window starts it again (app/Engine.qml), rather than stay silent for good. It gets an
// ALSA without devices, so no MIDI keyboard of the machine's is opened.
use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::time::{Duration, Instant};

#[test]
fn an_output_that_stops_ends_the_engine_for_the_window_to_start_again() {
    let dir = std::env::temp_dir().join(format!("nightstudio-watchdog-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let conf = dir.join("alsa.conf");
    std::fs::write(&conf, "# no devices\n").unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_nightstudio-engine"))
        .arg("serve")
        .env("STUDIO_AUDIO", "null")
        .env("STUDIO_AUDIO_STALL", "0.5")
        .env("ALSA_CONFIG_PATH", &conf)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let out = child.stdout.take().unwrap();
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            let _ = tx.send(line);
        }
    });
    let started = Instant::now();
    let ready = rx.recv_timeout(Duration::from_secs(10)).expect("ready");
    assert!(ready.contains("\"ok\":true"), "{ready}");
    writeln!(stdin, r#"{{"cmd": "play", "from": 0}}"#).unwrap();
    // A stalled engine still sends `pos` (it believes it plays): watched for a while only
    let mut said = None;
    while started.elapsed() < Duration::from_secs(8) {
        match rx.recv_timeout(Duration::from_millis(200)) {
            Ok(line) if line.contains("\"ev\":\"error\"") => {
                said = Some(line);
                break;
            }
            Ok(_) | Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(mpsc::RecvTimeoutError::Disconnected) => break,
        }
    }
    let Some(said) = said else {
        let _ = child.kill();
        let _ = child.wait();
        let _ = std::fs::remove_dir_all(&dir);
        panic!("no error said within 8 s: the engine went on silent");
    };
    assert!(said.contains("sound output stopped"), "{said}");
    // Gone by itself, within the watchdog's three seconds and a tick
    let mut status = None;
    while started.elapsed() < Duration::from_secs(10) {
        if let Some(s) = child.try_wait().unwrap() {
            status = Some(s);
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    let _ = child.kill();
    let _ = child.wait();
    let _ = std::fs::remove_dir_all(&dir);
    let status = status.expect("the engine exited");
    assert!(status.success(), "{status}");
    assert!(started.elapsed() < Duration::from_secs(6), "ended {:?} after it started", started.elapsed());
}

// An export under way when the output stops (the review's finding): it needs no sound card, so the engine waits for it
// before it ends, and the WAV is written whole rather than lost with a `.part` left behind
#[test]
fn an_export_under_way_is_finished_before_the_engine_ends() {
    let dir = std::env::temp_dir().join(format!("nightstudio-watchdog-export-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let conf = dir.join("alsa.conf");
    std::fs::write(&conf, "# no devices\n").unwrap();
    let exe = env!("CARGO_BIN_EXE_nightstudio-engine");
    // The bench song, slowed and lengthened to a few minutes: its export takes longer than the watchdog's 3 s
    let song = dir.join("heavy.studio");
    assert!(Command::new(exe).args(["bench", "--save"]).arg(&song).status().unwrap().success());
    let mut p: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(&song).unwrap()).unwrap();
    p["tempo"] = 20.into();
    p["bars"] = 16.into();
    let wav = dir.join("out.wav");
    let mut child = Command::new(exe)
        .arg("serve")
        .env("STUDIO_AUDIO", "null")
        .env("STUDIO_AUDIO_STALL", "0.2")
        .env("ALSA_CONFIG_PATH", &conf)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    let mut stdin = child.stdin.take().unwrap();
    let out = child.stdout.take().unwrap();
    let (tx, rx) = mpsc::channel();
    std::thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            let _ = tx.send(line);
        }
    });
    rx.recv_timeout(Duration::from_secs(10)).expect("ready");
    let cmd = serde_json::json!({"cmd": "export", "path": wav.to_string_lossy(), "project": p});
    writeln!(stdin, "{cmd}").unwrap();
    let started = Instant::now();
    let (mut exported, mut stopped) = (None, None);
    while started.elapsed() < Duration::from_secs(120) && stopped.is_none() {
        match rx.recv_timeout(Duration::from_millis(200)) {
            Ok(line) if line.contains("\"ev\":\"exported\"") => exported = Some(started.elapsed()),
            Ok(line) if line.contains("sound output stopped") => stopped = Some(started.elapsed()),
            Ok(_) | Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(mpsc::RecvTimeoutError::Disconnected) => break,
        }
    }
    let _ = child.kill();
    let _ = child.wait();
    let whole = std::fs::metadata(&wav).map(|m| m.len()).unwrap_or(0);
    let part = dir.join("out.wav.part").exists();
    let _ = std::fs::remove_dir_all(&dir);
    let exported = exported.expect("the export finished");
    assert!(exported > Duration::from_secs(4), "the export outlasted the watchdog's 3 s: {exported:?}");
    let stopped = stopped.expect("the engine still ends after it");
    assert!(stopped >= exported, "ended at {stopped:?}, before the export at {exported:?}");
    assert!(whole > 1_000_000 && !part, "the WAV written whole ({whole} bytes), no .part left");
}

// WAV files of recorded sound (#5318): a take written as it is recorded, in 32-bit float at the rate it came in (never
// converted on the way to disk), and read back for playing. The header's sizes are written again every so often while
// recording, so a take cut off by a crash or a power cut is still a WAV up to then; and a reader trusts the file's
// length over a size that says otherwise, for one cut off before its header was.
use std::fs::File;
use std::io::{BufWriter, Read, Seek, SeekFrom, Write};
use std::path::Path;

/// A float WAV's header: RIFF, fmt (18 bytes, IEEE float), fact, then data's own 8
const HEADER: u64 = 12 + 26 + 12 + 8;

pub struct Writer {
    w: BufWriter<File>,
    channels: u16,
    rate: u32,
    /// Samples written: a frame may come in two pieces (the ring pops what it has)
    samples: u64,
}

impl Writer {
    pub fn create(path: &Path, channels: u16, rate: u32) -> std::io::Result<Self> {
        let mut w = Writer { w: BufWriter::new(File::create(path)?), channels: channels.max(1), rate, samples: 0 };
        w.header()?;
        Ok(w)
    }

    fn header(&mut self) -> std::io::Result<()> {
        let ch = self.channels as u32;
        let frames = self.frames();
        let data = frames * ch as u64 * 4;
        // Past 4 GB the sizes can't be said: they stay at the most, and a reader goes by the file's length
        let size = |n: u64| n.min(u32::MAX as u64) as u32;
        let w = &mut self.w;
        w.write_all(b"RIFF")?;
        w.write_all(&size(HEADER - 8 + data).to_le_bytes())?;
        w.write_all(b"WAVEfmt ")?;
        w.write_all(&18u32.to_le_bytes())?;
        w.write_all(&3u16.to_le_bytes())?; // IEEE float
        w.write_all(&(ch as u16).to_le_bytes())?;
        w.write_all(&self.rate.to_le_bytes())?;
        w.write_all(&(self.rate * ch * 4).to_le_bytes())?;
        w.write_all(&((ch * 4) as u16).to_le_bytes())?;
        w.write_all(&32u16.to_le_bytes())?;
        w.write_all(&0u16.to_le_bytes())?;
        w.write_all(b"fact")?;
        w.write_all(&4u32.to_le_bytes())?;
        w.write_all(&size(frames).to_le_bytes())?;
        w.write_all(b"data")?;
        w.write_all(&size(data).to_le_bytes())?;
        Ok(())
    }

    /// Interleaved samples
    pub fn write(&mut self, samples: &[f32]) -> std::io::Result<()> {
        for s in samples {
            self.w.write_all(&s.to_le_bytes())?;
        }
        self.samples += samples.len() as u64;
        Ok(())
    }

    pub fn frames(&self) -> u64 {
        self.samples / self.channels as u64
    }

    /// Everything so far on the disk, the header saying how much: what a crash after this keeps
    pub fn flush(&mut self) -> std::io::Result<()> {
        self.w.flush()?;
        let end = self.w.stream_position()?;
        self.w.seek(SeekFrom::Start(0))?;
        self.header()?;
        self.w.seek(SeekFrom::Start(end))?;
        self.w.flush()?;
        self.w.get_ref().sync_data()
    }

    pub fn finish(mut self) -> std::io::Result<()> {
        self.flush()
    }
}

/// A sound file's samples, each channel its own (one or two; a file of more keeps its first two)
pub struct Audio {
    pub rate: u32,
    pub left: Vec<f32>,
    /// None: mono, the left played on both sides
    pub right: Option<Vec<f32>>,
}

impl Audio {
    #[cfg(test)]
    pub fn frames(&self) -> usize {
        self.left.len()
    }
    pub fn secs(&self) -> f64 {
        self.left.len() as f64 / self.rate.max(1) as f64
    }
}

fn u16_at(b: &[u8], i: usize) -> u16 {
    u16::from_le_bytes([b[i], b[i + 1]])
}
fn u32_at(b: &[u8], i: usize) -> u32 {
    u32::from_le_bytes([b[i], b[i + 1], b[i + 2], b[i + 3]])
}

/// Reads PCM (16, 24 or 32 bit) or float (32 or 64 bit) WAV. The data chunk runs to the file's end when its size says
/// more than there is (a take cut off), or when it is the last chunk and says less (its header not yet written again).
pub fn read(path: &Path) -> Result<Audio, String> {
    let mut bytes = Vec::new();
    File::open(path).and_then(|mut f| f.read_to_end(&mut bytes)).map_err(|e| e.to_string())?;
    if bytes.len() < 12 || &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err("not a WAV file".into());
    }
    let mut i = 12;
    let mut fmt: Option<(u16, u16, u32, u16)> = None;
    while i + 8 <= bytes.len() {
        let id = &bytes[i..i + 4];
        let size = u32_at(&bytes, i + 4) as usize;
        let body = i + 8;
        if id == b"fmt " && body + 16 <= bytes.len() {
            let mut tag = u16_at(&bytes, body);
            // WAVE_FORMAT_EXTENSIBLE: the real format is its sub-format's first two bytes
            if tag == 0xFFFE && size >= 40 && body + 26 <= bytes.len() {
                tag = u16_at(&bytes, body + 24);
            }
            fmt = Some((tag, u16_at(&bytes, body + 2), u32_at(&bytes, body + 4), u16_at(&bytes, body + 14)));
        } else if id == b"data" {
            let (tag, channels, rate, bits) = fmt.ok_or("no fmt chunk before the data")?;
            // What follows the size it says: another chunk (a LIST of tags), or more samples written since
            let after = body + size;
            let chunk_next = after + 8 <= bytes.len()
                && bytes[after..after + 4].iter().all(|c| c.is_ascii_alphanumeric() || *c == b' ')
                && after + 8 + u32_at(&bytes, after + 4) as usize <= bytes.len();
            let end = if size == 0 || after > bytes.len() || !chunk_next { bytes.len() } else { after };
            return decode(&bytes[body..end], tag, channels, rate, bits);
        }
        i = body + size + (size & 1);
    }
    Err("no data chunk".into())
}

fn decode(data: &[u8], tag: u16, channels: u16, rate: u32, bits: u16) -> Result<Audio, String> {
    let ch = channels.max(1) as usize;
    let width = (bits as usize).div_ceil(8);
    let sample: fn(&[u8]) -> f32 = match (tag, bits) {
        (3, 32) => |b| f32::from_le_bytes([b[0], b[1], b[2], b[3]]),
        (3, 64) => |b| f64::from_le_bytes([b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]]) as f32,
        (1, 16) => |b| i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0,
        (1, 24) => |b| (i32::from_le_bytes([0, b[0], b[1], b[2]]) >> 8) as f32 / 8_388_608.0,
        (1, 32) => |b| i32::from_le_bytes([b[0], b[1], b[2], b[3]]) as f32 / 2_147_483_648.0,
        _ => return Err(format!("a WAV of format {tag}, {bits} bits, which Studio doesn't read")),
    };
    let frames = data.len() / (width * ch);
    let mut left = Vec::with_capacity(frames);
    let mut right = (ch > 1).then(|| Vec::with_capacity(frames));
    for f in 0..frames {
        let at = f * width * ch;
        left.push(sample(&data[at..]));
        if let Some(r) = right.as_mut() {
            r.push(sample(&data[at + width..]));
        }
    }
    Ok(Audio { rate, left, right })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(name: &str) -> std::path::PathBuf {
        std::env::temp_dir().join(format!("nightstudio-wav-{}-{name}", std::process::id()))
    }

    #[test]
    fn a_take_reads_back_exactly() {
        let p = tmp("exact.wav");
        let mut w = Writer::create(&p, 2, 48000).unwrap();
        let samples: Vec<f32> = (0..2000).map(|i| ((i as f32) * 0.37).sin() * 0.9).collect();
        w.write(&samples).unwrap();
        w.finish().unwrap();
        let a = read(&p).unwrap();
        let _ = std::fs::remove_file(&p);
        assert_eq!((a.rate, a.frames()), (48000, 1000));
        let right = a.right.unwrap();
        for f in 0..1000 {
            assert_eq!(a.left[f], samples[2 * f]);
            assert_eq!(right[f], samples[2 * f + 1]);
        }
    }

    #[test]
    fn a_take_cut_off_keeps_what_was_flushed_and_more() {
        // A crash after a flush: the header says 100 frames, the file has 150 (the writer's buffer reached the disk)
        let p = tmp("cut.wav");
        let mut w = Writer::create(&p, 1, 48000).unwrap();
        w.write(&[0.5; 100]).unwrap();
        w.flush().unwrap();
        w.write(&[0.25; 50]).unwrap();
        w.w.flush().unwrap();
        std::mem::forget(w);
        let a = read(&p).unwrap();
        assert_eq!(a.frames(), 150);
        assert!(a.right.is_none());
        assert_eq!(a.left[149], 0.25);
        // Cut mid-sample: the whole frames only
        let len = std::fs::metadata(&p).unwrap().len();
        std::fs::OpenOptions::new().write(true).open(&p).unwrap().set_len(len - 2).unwrap();
        assert_eq!(read(&p).unwrap().frames(), 149);
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn sixteen_and_twentyfour_bit_pcm_read() {
        let p = tmp("pcm.wav");
        for (bits, bytes) in [(16u16, vec![0x00u8, 0x40]), (24, vec![0x00, 0x00, 0x40])] {
            let mut b = Vec::new();
            b.extend_from_slice(b"RIFF\0\0\0\0WAVEfmt ");
            b.extend_from_slice(&16u32.to_le_bytes());
            b.extend_from_slice(&1u16.to_le_bytes());
            b.extend_from_slice(&1u16.to_le_bytes());
            b.extend_from_slice(&44100u32.to_le_bytes());
            b.extend_from_slice(&0u32.to_le_bytes());
            b.extend_from_slice(&(bits / 8).to_le_bytes());
            b.extend_from_slice(&bits.to_le_bytes());
            b.extend_from_slice(b"data");
            b.extend_from_slice(&(bytes.len() as u32).to_le_bytes());
            b.extend_from_slice(&bytes);
            std::fs::write(&p, &b).unwrap();
            let a = read(&p).unwrap();
            assert_eq!((a.rate, a.left.clone()), (44100, vec![0.5]), "{bits} bit");
        }
        let _ = std::fs::remove_file(&p);
    }
}

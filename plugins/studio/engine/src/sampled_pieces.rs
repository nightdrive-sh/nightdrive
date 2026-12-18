// A SoundFont drum kit's pieces (#5431): a piece turned from where the kit has it plays on a MIDI channel of its own,
// whose Volume and Pan are its level and place. The SoundFont player mixes every voice into one stereo pair, so a
// channel's controls are the only way to set one key's apart; rustysynth glides a ringing voice to a channel's new
// level over its block, so a knob's step doesn't click. The pieces left as the kit has them stay on channel 10 as
// before.
//
// A channel's Volume goes up only to 4.3 dB over the level the player starts it at, which is why a piece's Volume ends
// at +4 dB (pieces::MAX_DB). Turning every channel down for more room would change the kit at its defaults: the player
// leaves out a voice under a fixed level, so its tails would end sooner.
//
// A kit's choke groups (the hats: a closed one stops an open one) are the SoundFont's exclusive classes, which the
// player keeps within a channel: once a piece of a group is turned, every piece of the group gets a channel of its own
// (one left as the kit has it sounds the same there), and a piece striking stops the others' channels at once, as the
// player stops a voice of the group. Letting them go instead wasn't enough: a SoundFont's open hat can ring long after.
use crate::pieces::Pieces;
use rustysynth::{SoundFont, Synthesizer};

/// The SoundFont's drum channel (MIDI's 10)
pub const DRUM_CHANNEL: i32 = 9;
/// A channel's Volume (14-bit) at the kit's level: the player's default (100 << 7)
const BASE_VOLUME: f32 = 12800.0;
/// A channel's Pan (14-bit) in the middle, as the player starts it
const CENTRE_PAN: i32 = 64 << 7;

pub struct KitPieces {
    /// The channel each key plays on
    chan: [i32; 128],
    /// The key each channel holds (−1 none; channel 10's is every plain key)
    owner: [i32; 16],
    /// Volume and Pan last sent to each channel
    sent: [(i32, i32); 16],
    /// Where the search for a free channel starts: after the last one taken, so one just freed (its tail still
    /// fading) is the last to take another key's settings
    next: usize,
    /// Each key's choke groups in the kit (the SoundFont's exclusive classes, a bit each): a key can be in more than
    /// one, a layer each (GeneralUser's open hat)
    class: [u64; 128],
}

impl KitPieces {
    /// Every other channel set to play the kit; the drum channel is left as it was
    pub fn new(synth: &mut Synthesizer, font: &SoundFont, program: u8) -> Self {
        let base = BASE_VOLUME as i32;
        for ch in (0..16).filter(|&c| c != DRUM_CHANNEL) {
            // Bank 128 is the drum kits' (the player adds 128 on the drum channel only)
            synth.process_midi_message(ch, 0xB0, 0x00, 128);
            synth.process_midi_message(ch, 0xC0, program as i32, 0);
        }
        KitPieces {
            chan: [DRUM_CHANNEL; 128],
            owner: [-1; 16],
            sent: [(base, CENTRE_PAN); 16],
            next: 0,
            class: classes(font, program),
        }
    }

    pub fn channel(&self, key: u8) -> i32 {
        self.chan[key as usize & 127]
    }

    /// Whether key needs a channel of its own: turned, or in a choke group with one turned
    fn own(&self, p: &Pieces, key: u8) -> bool {
        let c = self.class[key as usize];
        !p.plain(key) || (c != 0 && (0..128u8).any(|k| self.class[k as usize] & c != 0 && !p.plain(k)))
    }

    /// The keys turned on channels of their own (a key already on one keeps it), and each channel's Volume and Pan
    /// sent where they changed. Past the 15 channels a turned key plays as the kit has it.
    pub fn set(&mut self, synth: &mut Synthesizer, p: &Pieces) {
        for ch in 0..16 {
            let k = self.owner[ch];
            if k >= 0 && !self.own(p, k as u8) {
                self.owner[ch] = -1;
                self.chan[k as usize] = DRUM_CHANNEL;
                // Its voices let go now: their key's next note-off goes to the drum channel, and a looped sample (a
                // GeneralUser tom) would ring out its whole length; a choke on the drum channel wouldn't reach them
                synth.note_off_all_channel(ch as i32, false);
            }
        }
        for key in 0..128u8 {
            if self.chan[key as usize] != DRUM_CHANNEL || !self.own(p, key) {
                continue;
            }
            let free = |c: &usize| *c != DRUM_CHANNEL as usize && self.owner[*c] < 0;
            let Some(ch) = (0..16).map(|i| (self.next + i) % 16).find(free) else { break };
            self.next = (ch + 1) % 16;
            self.owner[ch] = key as i32;
            self.chan[key as usize] = ch as i32;
        }
        for ch in 0..16 {
            let k = self.owner[ch];
            if k < 0 {
                continue;
            }
            let (g, pan) = (p.gain[k as usize], p.pan[k as usize]);
            let vol = (BASE_VOLUME * g.max(0.0).sqrt()).round().clamp(0.0, 16383.0) as i32;
            let pan =
                if pan == 0.0 { CENTRE_PAN } else { ((pan + 1.0) * 0.5 * 16383.0).round().clamp(0.0, 16383.0) as i32 };
            let (sv, sp) = self.sent[ch];
            if vol != sv {
                synth.process_midi_message(ch as i32, 0xB0, 0x07, vol >> 7);
                synth.process_midi_message(ch as i32, 0xB0, 0x27, vol & 0x7F);
            }
            if pan != sp {
                synth.process_midi_message(ch as i32, 0xB0, 0x0A, pan >> 7);
                synth.process_midi_message(ch as i32, 0xB0, 0x2A, pan & 0x7F);
            }
            self.sent[ch] = (vol, pan);
        }
    }

    /// Before key strikes: the others of its choke group on another channel stopped, as the player stops those on
    /// its own (one on a channel of its own at once, as the player does; one on the drum channel let go)
    pub fn choke(&self, synth: &mut Synthesizer, key: u8) {
        let c = self.class[key as usize & 127];
        if c == 0 {
            return;
        }
        let ch = self.channel(key);
        for other in 0..128u8 {
            let oc = self.channel(other);
            if other == key || self.class[other as usize] & c == 0 || oc == ch {
                continue;
            }
            if oc == DRUM_CHANNEL {
                synth.note_off(oc, other as i32);
            } else {
                synth.note_off_all_channel(oc, true);
            }
        }
    }
}

/// Each key's exclusive classes in the kit, at any velocity, a bit each (a class's number past 63 shares a bit: a choke
/// too many rather than one missed): the kit's preset in the drum bank, or the standard kit's where the SoundFont
/// lacks it (as the player falls back)
fn classes(font: &SoundFont, program: u8) -> [u64; 128] {
    let mut out = [0; 128];
    let presets = font.get_presets();
    let find = |prog: i32| presets.iter().find(|p| p.get_bank_number() == 128 && p.get_patch_number() == prog);
    let Some(preset) = find(program as i32).or_else(|| find(0)) else { return out };
    let instruments = font.get_instruments();
    for (key, class) in out.iter_mut().enumerate() {
        let k = key as i32;
        for pr in preset.get_regions().iter().filter(|r| (0..128).any(|v| r.contains(k, v))) {
            let Some(inst) = instruments.get(pr.get_instrument_id()) else { continue };
            for ir in inst.get_regions().iter().filter(|r| (0..128).any(|v| r.contains(k, v))) {
                if ir.get_exclusive_class() > 0 {
                    *class |= 1 << (ir.get_exclusive_class() & 63);
                }
            }
        }
    }
    out
}

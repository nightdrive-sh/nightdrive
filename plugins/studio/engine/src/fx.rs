// The master's limiter, the song's last stage after its own effects (#5382: the shared reverb and delay every track
// sent to were here, until the tracks' own effects and the master's chain took their place).

/// The master's last stage: a gentle saturation that only bends what nears full scale, so a loud song doesn't clip
/// into crackle
#[inline]
pub fn limit(x: f32) -> f32 {
    const KNEE: f32 = 0.8;
    let a = x.abs();
    if a <= KNEE {
        x
    } else {
        let over = (a - KNEE) / (1.0 - KNEE);
        x.signum() * (KNEE + (1.0 - KNEE) * over.tanh())
    }
}

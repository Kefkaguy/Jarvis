use anyhow::{Result, ensure};
use rustfft::{FftPlanner, num_complex::Complex};
use serde::{Deserialize, Serialize};
pub const RATE: usize = 24000;
const N: usize = 2048;
const H: usize = 512;
#[derive(Serialize, Deserialize, Clone)]
pub struct Dna {
    pub seconds: f32,
    pub bpm: Option<f32>,
    pub pulse: f32,
    pub vector: Vec<f32>,
    pub timeline: Vec<Vec<f32>>,
}
fn mean(x: &[f32]) -> f32 {
    x.iter().sum::<f32>() / x.len() as f32
}
fn tempo(x: &[f32]) -> (Option<f32>, f32) {
    let m = mean(x);
    let y: Vec<_> = x.iter().map(|v| v - m).collect();
    let power = y.iter().map(|a| a * a).sum::<f32>();
    if y.len() < 180 || power < 1e-6 {
        return (None, 0.);
    }
    let ac: Vec<f32> = (0..=48)
        .map(|lag| y.iter().zip(&y[lag..]).map(|(a, b)| a * b).sum::<f32>() / power)
        .collect();
    let mut best = (0., 0., 0.);
    for lag in 13..=47 {
        let (a, b, c) = (ac[lag - 1], ac[lag], ac[lag + 1]);
        if b < a || b < c || b <= 0. {
            continue;
        }
        let offset = 0.5 * (c - a) / (2. * b - a - c).max(1e-7);
        let bpm = 60. * RATE as f32 / (H as f32 * (lag as f32 + offset));
        // Smooth neighboring bins and prefer common tempi when octaves compete.
        let score = (b + 0.5 * (a + c)) * (-0.55 * (bpm / 115.).log2().powi(2)).exp();
        if score > best.0 {
            best = (score, bpm, b);
        }
    }
    ((best.2 > 0.18).then_some(best.1), best.2)
}
pub fn analyze(samples: &[f32]) -> Result<Dna> {
    analyze_channel(samples)?.ok_or_else(|| anyhow::anyhow!("silent input"))
}

pub fn analyze_channel(samples: &[f32]) -> Result<Option<Dna>> {
    ensure!(
        samples.len() >= RATE && samples.iter().all(|s| s.is_finite()),
        "need at least one second of finite audio"
    );
    let fft = FftPlanner::new().plan_fft_forward(N);
    let win: Vec<_> = (0..N)
        .map(|i| 0.5 - 0.5 * (std::f32::consts::TAU * i as f32 / N as f32).cos())
        .collect();
    let mut buf = vec![Complex::default(); N];
    let mut prev = vec![0f32; N / 2];
    let mut frames = vec![];
    let mut onset = vec![];
    for frame in samples.windows(N).step_by(H) {
        for ((b, x), w) in buf.iter_mut().zip(frame).zip(&win) {
            *b = Complex::new(x * w, 0.)
        }
        fft.process(&mut buf);
        let mut v = vec![0f32; 21];
        let mut total = 0.;
        let mut flux = 0.;
        for k in 2..N / 2 {
            let hz = (k * RATE) as f32 / N as f32;
            let p = buf[k].norm_sqr();
            total += p;
            let mag = (1. + p.sqrt()).ln();
            flux += (mag - prev[k]).max(0.);
            prev[k] = mag;
            v[[60., 150., 400., 1000., 2500., 6000.].partition_point(|&b| hz >= b)] += p;
            v[7] += hz * p;
            if (55.0..=4000.).contains(&hz) {
                let note = (69. + 12. * (hz / 440.).log2()).round() as usize;
                v[9 + note % 12] += p;
            }
        }
        let chroma = v[9..].iter().sum::<f32>().max(1e-10);
        for i in 0..8 {
            v[i] /= total.max(1e-10)
        }
        for a in &mut v[9..] {
            *a /= chroma
        }
        v[8] = 10.
            * (frame.iter().map(|a| a * a).sum::<f32>() / N as f32)
                .max(1e-10)
                .log10();
        onset.push(flux);
        frames.push(v);
    }
    if !frames.iter().any(|v| v[8] > -85.) {
        return Ok(None);
    }
    let summary = |rows: &[Vec<f32>]| {
        let mut out = vec![];
        for i in 0..21 {
            let col: Vec<_> = rows.iter().map(|r| r[i]).collect();
            let m = mean(&col);
            out.extend([
                m,
                (col.iter().map(|a| (a - m).powi(2)).sum::<f32>() / col.len() as f32).sqrt(),
                col.iter().copied().fold(f32::MIN, f32::max),
            ]);
        }
        out
    };
    let (bpm, pulse) = tempo(&onset);
    Ok(Some(Dna {
        seconds: samples.len() as f32 / RATE as f32,
        bpm,
        pulse,
        vector: summary(&frames),
        timeline: frames.chunks(4 * RATE / H).map(summary).collect(),
    }))
}

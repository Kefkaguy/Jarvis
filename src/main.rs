mod audio;
use anyhow::{Context, Result, ensure};
use audio::Dna;
use serde_json::json;
use std::{io::stdin, process::Command};
fn compare(a: &Dna, b: &Dna) -> serde_json::Value {
    let delta = |i: usize| (a.vector[i] - b.vector[i]).abs();
    let band = (0..7).map(|i| delta(i * 3)).sum::<f32>() / 2.;
    let chroma = (9..21).map(|i| delta(i * 3)).sum::<f32>() / 2.;
    let dynamics = (delta(25) / 20.).min(1.);
    let brightness = delta(21) / 12000.;
    let tempo = match (a.bpm, b.bpm) {
        (Some(x), Some(y)) => Some((x / y).log2().abs().min(1.)),
        _ => None,
    };
    let d = (0.35 * band
        + 0.25 * chroma
        + 0.1 * dynamics
        + 0.1 * brightness
        + 0.2 * tempo.unwrap_or(0.))
        / if tempo.is_some() { 1. } else { 0.8 };
    json!({"distance":d,"band_distance":band,"chroma_distance":chroma,"centroid_delta_hz":delta(21),"dynamic_spread_delta_db":delta(25),"tempo_distance":tempo})
}
fn main() -> Result<()> {
    let args: Vec<_> = std::env::args_os().collect();
    if args.get(1).is_some_and(|x| x == "compare") {
        let (seed, others): (Dna, Vec<Dna>) = serde_json::from_reader(stdin().lock())?;
        println!(
            "{}",
            serde_json::to_string(&others.iter().map(|b| compare(&seed, b)).collect::<Vec<_>>())?
        );
        return Ok(());
    }
    if args.get(1).is_some_and(|s| s == "pcm") {
        use std::io::Read;
        let mut bytes = Vec::new();
        stdin().lock().read_to_end(&mut bytes)?;
        ensure!(
            !bytes.is_empty() && bytes.len() % 20 == 0,
            "expected five equal planar float channels"
        );
        let mut result = Vec::new();
        for frame in bytes.chunks_exact(bytes.len() / 5) {
            let x: Vec<_> = frame
                .chunks_exact(4)
                .map(|v| f32::from_le_bytes(v.try_into().unwrap()))
                .collect();
            let channel = audio::analyze_channel(&x)?;
            ensure!(!result.is_empty() || channel.is_some(), "silent input");
            result.push(channel);
        }
        println!("{}", serde_json::to_string(&result)?);
        return Ok(());
    }
    let file = args.get(1).context("expected audio path")?;
    let output = Command::new("ffmpeg")
        .args(["-nostdin", "-v", "error", "-threads", "1", "-i"])
        .arg(file)
        .args([
            "-map", "0:a:0", "-ac", "1", "-ar", "24000", "-f", "f32le", "pipe:1",
        ])
        .output()?;
    ensure!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let samples: Vec<_> = output
        .stdout
        .chunks_exact(4)
        .map(|v| f32::from_le_bytes(v.try_into().unwrap()))
        .collect();
    drop(output);
    println!("{}", serde_json::to_string(&audio::analyze(&samples)?)?);
    Ok(())
}

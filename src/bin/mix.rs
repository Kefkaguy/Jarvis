// Streaming input avoids 10,000 process launches on Windows.
#[path = "../audio.rs"]
mod audio;

use anyhow::ensure;
use std::io::{self, Read, Write};

fn main() -> anyhow::Result<()> {
    let mut reader = io::stdin().lock();
    let mut output = io::stdout().lock();
    loop {
        let mut header = [0; 4];
        reader.read_exact(&mut header)?;
        let n = u32::from_le_bytes(header) as usize;
        if n == 0 {
            break;
        }
        ensure!(n <= audio::RATE * 60, "oversized excerpt");
        let mut data = vec![0; 4 * n];
        reader.read_exact(&mut data)?;
        let samples: Vec<_> = data
            .chunks_exact(4)
            .map(|v| f32::from_le_bytes(v.try_into().unwrap()))
            .collect();
        let dna = audio::analyze(&samples)?;
        serde_json::to_writer(&mut output, &dna)?;
        writeln!(output)?;
        output.flush()?;
    }
    Ok(())
}

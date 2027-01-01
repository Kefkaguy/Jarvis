//! Meaning of words, without a model that has to run. Half a million pieces of words in a hundred languages each have a place in a
//! space of 256 directions, and a text lies where its pieces lie on average. The table is one file that is mapped and not loaded.
use anyhow::{Context, Result, bail};
use memmap2::Mmap;
use std::{fs::File, io::Write, path::Path};
use unicode_normalization::UnicodeNormalization;

pub const DIM: usize = 256;
pub type Place = [i8; DIM];
/// A direction has parts around 1/16. They are stretched to fill a byte.
const SPREAD: f32 = 508.;
const MAGIC: &[u8; 8] = b"KEFWORD1";
const HEAD: usize = 32;

fn step(h: u64, b: u8) -> u64 {
    (h ^ b as u64).wrapping_mul(0x100000001b3)
}
const SEED: u64 = 0xcbf29ce484222325;

pub struct Words {
    map: Mmap,
    n: usize,
    slots: usize,
    longest: usize,
    at: [usize; 5], // slots, offsets, scores, scales, places; the letters come last
    letters: usize,
}
impl Words {
    pub fn open(path: &Path) -> Result<Self> {
        let map = unsafe { Mmap::map(&File::open(path)?)? };
        if map.len() < HEAD || &map[..8] != MAGIC {
            bail!("Not a word table")
        }
        let g = |i: usize| u32::from_le_bytes(map[i..i + 4].try_into().unwrap()) as usize;
        let (n, slots, longest) = (g(8), g(12), g(16).min(40));
        let mut at = [HEAD; 5];
        for (i, size) in [slots * 4, (n + 1) * 4, n * 4, n * 4].iter().enumerate() {
            at[i + 1] = at[i] + size;
        }
        let letters = at[4] + n * DIM;
        if map.len() < letters + g(20) {
            bail!("The word table is cut off")
        }
        Ok(Self { map, n, slots, longest, at, letters })
    }
    fn number(&self, table: usize, i: usize) -> u32 {
        let p = self.at[table] + i * 4;
        u32::from_le_bytes(self.map[p..p + 4].try_into().unwrap())
    }
    fn piece(&self, hash: u64, text: &[u8]) -> Option<usize> {
        let mut slot = hash as usize & (self.slots - 1);
        loop {
            let id = self.number(0, slot) as usize;
            if id == 0 {
                return None;
            }
            let (a, b) = (self.number(1, id - 1) as usize, self.number(1, id) as usize);
            if &self.map[self.letters + a..self.letters + b] == text {
                return Some(id - 1);
            }
            slot = (slot + 1) & (self.slots - 1);
        }
    }
    /// The most likely way to cut the text into known pieces.
    fn cut(&self, text: &str) -> Vec<usize> {
        let mut line = String::with_capacity(text.len() + 8);
        line.push('▁');
        let mut gap = true;
        for c in text.nfkc().flat_map(char::to_lowercase) {
            let sign = c.is_ascii_punctuation(); // stands alone in this vocabulary
            if (sign || c.is_whitespace() || c.is_control()) && !gap {
                line.push('▁');
                gap = true;
            }
            if !(c.is_whitespace() || c.is_control()) {
                line.push(c);
                gap = false;
            }
            if sign {
                line.push('▁');
                gap = true;
            }
        }
        if gap && line.len() > 3 {
            line.pop();
        }
        let raw = line.as_bytes();
        let mut best = vec![(f32::NEG_INFINITY, 0usize, usize::MAX); raw.len() + 1];
        best[0].0 = 0.;
        for from in 0..raw.len() {
            if !line.is_char_boundary(from) || best[from].0 == f32::NEG_INFINITY {
                continue;
            }
            let (so_far, mut hash, mut letters, mut first) = (best[from].0, SEED, 0, 0);
            for to in from + 1..=raw.len() {
                hash = step(hash, raw[to - 1]);
                if !line.is_char_boundary(to) {
                    continue;
                }
                letters += 1;
                if letters == 1 {
                    first = to;
                }
                // No piece reaches over a gap, so the next word need not be tried.
                if letters > self.longest || letters > 1 && raw[..to].ends_with("▁".as_bytes()) {
                    break;
                }
                if let Some(id) = self.piece(hash, &raw[from..to]) {
                    let score = so_far + f32::from_bits(self.number(2, id));
                    if score > best[to].0 {
                        best[to] = (score, from, id);
                    }
                }
            }
            if so_far - 24. > best[first].0 {
                best[first] = (so_far - 24., from, usize::MAX); // a letter the table does not know
            }
        }
        let (mut out, mut at) = (vec![], raw.len());
        while at > 0 {
            let (_, from, id) = best[at];
            if id != usize::MAX {
                out.push(id);
            }
            at = from;
        }
        out
    }
    pub fn place(&self, text: &str) -> Option<Place> {
        let mut sum = [0f32; DIM];
        let pieces = self.cut(text);
        for &id in pieces.iter().filter(|&&id| id > 1 && id < self.n) {
            let (scale, from) = (f32::from_bits(self.number(3, id)), self.at[4] + id * DIM);
            for (s, v) in sum.iter_mut().zip(&self.map[from..from + DIM]) {
                *s += scale * (*v as i8) as f32
            }
        }
        unit(&sum)
    }
}
fn unit(sum: &[f32; DIM]) -> Option<Place> {
    let length = sum.iter().map(|v| v * v).sum::<f32>().sqrt();
    (length > 1e-6).then(|| std::array::from_fn(|i| (sum[i] / length * SPREAD).round().clamp(-127., 127.) as i8))
}
/// How near two places are, from -1 to 1.
pub fn near(a: &Place, b: &[i8]) -> f32 {
    a.iter().zip(b).map(|(x, y)| *x as i32 * *y as i32).sum::<i32>() as f32 / (SPREAD * SPREAD)
}
/// The middle of several places.
pub fn middle<'a>(places: impl Iterator<Item = &'a [i8]>) -> Option<Place> {
    let mut sum = [0f32; DIM];
    places.for_each(|p| sum.iter_mut().zip(p).for_each(|(s, v)| *s += *v as f32));
    unit(&sum)
}

/// Turns the published table (four bytes a number) into ours (one byte), with the vocabulary beside it.
pub fn pack(model: &Path, vocabulary: &Path, out: &Path) -> Result<()> {
    let list: serde_json::Value = serde_json::from_reader(std::io::BufReader::new(File::open(vocabulary)?))?;
    let list = list["model"]["vocab"].as_array().context("No vocabulary")?;
    let map = unsafe { Mmap::map(&File::open(model)?)? };
    let head = u64::from_le_bytes(map[..8].try_into()?) as usize;
    let info: serde_json::Value = serde_json::from_slice(&map[8..8 + head])?;
    let n = list.len();
    let data = &map[8 + head + info["embeddings"]["data_offsets"][0].as_u64().context("No table")? as usize..];
    if info["embeddings"]["shape"] != serde_json::json!([n, DIM]) || info["embeddings"]["dtype"] != "F32" || data.len() < n * DIM * 4 {
        bail!("The table does not fit its vocabulary")
    }
    let slots = (n * 2).next_power_of_two();
    let (mut table, mut offsets, mut letters, mut longest) = (vec![0u32; slots], vec![0u32], vec![], 0);
    let (mut scores, mut scales, mut places) = (vec![], vec![], Vec::with_capacity(n * DIM));
    for (id, row) in list.iter().enumerate() {
        let word = row[0].as_str().context("No word")?;
        longest = longest.max(word.chars().count());
        letters.extend_from_slice(word.as_bytes());
        offsets.push(letters.len() as u32);
        scores.push((row[1].as_f64().unwrap_or(-20.) as f32).to_bits());
        let mut slot = word.bytes().fold(SEED, step) as usize & (slots - 1);
        while table[slot] != 0 {
            slot = (slot + 1) & (slots - 1)
        }
        table[slot] = id as u32 + 1;
        let v: Vec<f32> = data[id * DIM * 4..(id + 1) * DIM * 4].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let scale = v.iter().fold(1e-9f32, |m, x| m.max(x.abs())) / 127.;
        scales.push(scale.to_bits());
        places.extend(v.iter().map(|x| (x / scale).round() as i8 as u8));
    }
    let fresh = out.with_extension("part");
    let mut f = std::io::BufWriter::new(File::create(&fresh)?);
    f.write_all(MAGIC)?;
    for v in [n, slots, longest, letters.len(), 0, 0] {
        f.write_all(&(v as u32).to_le_bytes())?
    }
    for part in [&table, &offsets, &scores, &scales] {
        for v in part.iter() {
            f.write_all(&v.to_le_bytes())?
        }
    }
    f.write_all(&places)?;
    f.write_all(&letters)?;
    f.into_inner()?.sync_all()?;
    std::fs::rename(fresh, out)?;
    Ok(())
}

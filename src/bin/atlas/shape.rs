//! The folders of this PC as a cloud of points, in the form the particles of the interface take: for each point its place (three signed
//! bytes), how bright it is, and which way its surface looks. First a folder, then it opens into the tree with what was found alight.
use anyhow::Result;
use rusqlite::Connection;
use crate::store::below;
use serde_json::{Value as V, json};
use std::{collections::{BTreeMap, HashMap}, f32::consts::{PI, TAU}};

const N: usize = 12000;
type P3 = [f32; 3];

struct Dice(u64);
impl Dice {
    fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 40) as f32 / (1u64 << 24) as f32
    }
    fn round(&mut self) -> f32 {
        self.next() + self.next() + self.next() - 1.5
    }
}
struct Cloud {
    points: Vec<(P3, f32, P3)>,
    dice: Dice,
}
impl Cloud {
    fn new() -> Self {
        Self { points: Vec::with_capacity(N), dice: Dice(0x9e3779b97f4a7c15) }
    }
    fn add(&mut self, at: P3, light: f32, out: P3) {
        self.points.push((at, light, out))
    }
    /// A sheet with soft corners. Its rim is brighter, that is what makes it read as an object.
    fn sheet(&mut self, n: usize, c: P3, w: f32, h: f32, light: f32, lean: f32) {
        let (sin, cos) = lean.sin_cos();
        for i in 0..n {
            let rim = i % 5 < 2;
            let (mut x, mut y) = (self.dice.next() - 0.5, self.dice.next() - 0.5);
            if rim {
                if self.dice.next() < w / (w + h) { y = 0.5f32.copysign(y) } else { x = 0.5f32.copysign(x) }
            }
            let (x, y) = (x * w, y * h);
            self.add([c[0] + x, c[1] + y * cos, c[2] + y * sin], if rim { (light * 1.5).min(1.) } else { light * 0.62 }, [0., -sin, cos]);
        }
    }
    fn folder(&mut self, n: usize, c: P3, w: f32, light: f32) {
        let h = w * 0.72;
        self.sheet(n * 30 / 100, [c[0], c[1], c[2] - w * 0.1], w, h, light * 0.7, 0.);
        self.sheet(n * 12 / 100, [c[0] - w * 0.29, c[1] + h * 0.56, c[2] - w * 0.1], w * 0.38, h * 0.14, light * 0.8, 0.);
        self.sheet(n * 58 / 100, [c[0], c[1] - h * 0.06, c[2] + w * 0.1], w, h * 0.84, light, -0.16);
    }
    fn way(&mut self, n: usize, a: P3, b: P3, light: f32) {
        let bend = [(a[0] + b[0]) / 2., (a[1] + b[1]) / 2. + 0.05 * (b[0] - a[0]).abs(), (a[2] + b[2]) / 2. - 0.12];
        for i in 0..n {
            let t = (i as f32 + self.dice.next()) / n as f32;
            let at: P3 = std::array::from_fn(|k| (1. - t) * (1. - t) * a[k] + 2. * t * (1. - t) * bend[k] + t * t * b[k] + self.dice.round() * 0.004);
            self.add(at, light * (0.55 + 0.45 * t), [0.; 3]);
        }
    }
    fn dust(&mut self, n: usize, c: P3, r: f32, light: f32) {
        for _ in 0..n {
            let (a, d) = (self.dice.next() * TAU, r * (0.75 + 0.5 * self.dice.next()));
            let y = self.dice.round() * r * 0.5;
            let light = light * (0.4 + self.dice.next() * 0.6);
            self.add([c[0] + a.cos() * d, c[1] + y, c[2] + a.sin() * d * 0.7], light, [0.; 3]);
        }
    }
    /// Rows one under the other, as the interface reads them. Places reach from -1 to 1, `wide` is what the page stretches them by.
    fn pack(mut self, wide: f32) -> String {
        let most = self.points.len();
        while self.points.len() < N {
            let p = self.points[(self.dice.next() * most as f32) as usize % most];
            self.points.push(p);
        }
        // Mixed, so that on the way from one shape to the next the particles cross.
        for i in (1..self.points.len()).rev() {
            let j = (self.dice.next() * (i + 1) as f32) as usize % (i + 1);
            self.points.swap(i, j);
        }
        let mut out = vec![0u8; N * 7];
        for (i, (at, light, side)) in self.points.iter().take(N).enumerate() {
            for c in 0..3 {
                out[c * N + i] = (at[c] / wide * 127.).clamp(-127., 127.) as i8 as u8;
                out[(c + 4) * N + i] = (side[c] * 127.) as i8 as u8;
            }
            out[3 * N + i] = (light.clamp(0., 1.) * 255.) as u8;
        }
        base64(&out)
    }
}
fn base64(raw: &[u8]) -> String {
    const L: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(raw.len() * 4 / 3 + 4);
    for c in raw.chunks(3) {
        let v = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        for i in 0..4 {
            out.push(if i <= c.len() { L[(v >> (18 - 6 * i) & 63) as usize] as char } else { '=' })
        }
    }
    out
}
/// One large folder with sheets in it. This is what is seen while he searches.
pub fn closed() -> V {
    let mut c = Cloud::new();
    for (i, lift) in [0.30f32, 0.42, 0.24].iter().enumerate() {
        c.sheet(1100, [-0.16 + i as f32 * 0.17, lift - 0.06, -0.02 + i as f32 * 0.03], 0.5, 0.62, 0.85, 0.);
    }
    c.folder(8700, [0., -0.1, 0.], 1.16, 0.55);
    json!({"points":c.pack(1.),"wide":1.,"labels":[]})
}

struct Node {
    name: String,
    path: String,
    files: usize,
    hits: Vec<i64>,
    below: Vec<Node>,
}
fn leaf(path: &str) -> String {
    path.rsplit('\\').find(|p| !p.is_empty()).unwrap_or(path).to_owned()
}
/// The folders of each root, the ones with something found in them first and then the fullest.
fn tree(db: &Connection, hits: &HashMap<i64, String>, inside: &str) -> Result<Vec<Node>> {
    let mut roots: Vec<String> = db.prepare("SELECT path FROM roots")?.query_map([], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
    roots.sort();
    if !inside.is_empty() {
        roots = vec![inside.to_owned()]
    }
    let nested = |r: &String| roots.iter().any(|o| o != r && o.len() > 3 && r.starts_with(&below(o)));
    let tops: Vec<String> = roots.iter().filter(|r| !nested(r)).cloned().collect();
    let mut counts: BTreeMap<String, usize> = BTreeMap::new();
    let mut q = db.prepare("SELECT folder,count(*) FROM items WHERE source='file' AND kind<>'folder' GROUP BY folder")?;
    for r in q.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))? {
        let (f, n): (String, usize) = r?;
        counts.insert(f, n);
    }
    let mut out = vec![];
    for top in tops.clone() {
        // On a whole disk the folders people use stand for themselves, and not once more inside it.
        let other = |f: &str| tops.iter().any(|o| o.len() > top.len() && (f == o || f.starts_with(&below(o))));
        let mut children: HashMap<String, (usize, Vec<i64>)> = HashMap::new();
        let (mut whole, mut own) = (0, vec![]);
        let below = below(&top);
        for (f, n) in counts.range(top.clone()..).take_while(|(f, _)| f.starts_with(&top)).filter(|(f, _)| !other(f)) {
            if *f == top {
                whole += n;
            } else if let Some(rest) = f.strip_prefix(&below) {
                whole += n;
                children.entry(rest.split('\\').next().unwrap_or_default().to_owned()).or_default().0 += n;
            }
        }
        for (id, folder) in hits.iter().filter(|h| !other(h.1)) {
            if *folder == top {
                own.push(*id)
            } else if let Some(rest) = folder.strip_prefix(&below) {
                children.entry(rest.split('\\').next().unwrap_or_default().to_owned()).or_default().1.push(*id)
            }
        }
        let mut list: Vec<Node> = children.into_iter().map(|(n, (files, hits))| Node { path: format!("{below}{n}"), name: n, files, hits, below: vec![] }).collect();
        list.sort_by_key(|n| std::cmp::Reverse((n.hits.len().min(1), n.files)));
        out.push(Node { name: leaf(&top), path: top, files: whole, hits: own, below: list });
    }
    out.retain(|n| n.files > 0);
    out.sort_by_key(|n| std::cmp::Reverse(n.files));
    out.truncate(8);
    Ok(out)
}
pub fn open(db: &Connection, ids: &[i64], inside: &str, wide: f32) -> Result<V> {
    let mut hits = HashMap::new();
    for id in ids.iter().take(60) {
        if let Ok(f) = db.query_row("SELECT folder FROM items WHERE id=? AND source='file'", [id], |r| r.get::<_, String>(0)) {
            hits.insert(*id, f);
        }
    }
    let tops = tree(db, &hits, inside)?;
    let (mut c, mut labels, mut spots) = (Cloud::new(), vec![], serde_json::Map::new());
    let wide = wide.clamp(1., 3.2);
    let reach = wide * 1.02; // half of what can be seen from side to side
    let middle: P3 = [0., 0.02, 0.];
    c.folder(1500, middle, 0.46, 0.8);
    labels.push(json!({"name":if inside.is_empty() { "This PC".to_owned() } else { leaf(inside) },"path":inside,"at":[0., -0.27, 0.],"hits":0,"files":0,"level":0}));
    // A single top would only repeat the middle, so what is in it moves up.
    let tops: Vec<Node> = if tops.len() == 1 { tops.into_iter().next().map(|t| t.below).unwrap_or_default().into_iter().take(9).collect() } else { tops };
    let n = tops.len().max(1);
    let room = N - 1500;
    for (i, top) in tops.iter().enumerate() {
        // Left and right in turn, spread over the height, a little in depth.
        let side = if i % 2 == 0 { -1. } else { 1. };
        let rows = if i % 2 == 0 { n.div_ceil(2) } else { n / 2 };
        let row = (i / 2) as f32;
        let y = if rows == 1 { 0.05 } else { 0.66 - 1.24 * row / (rows - 1) as f32 };
        let bow = (y * 1.25).cos();
        let at: P3 = [side * (0.4 + 0.1 * bow) * reach.min(2.6), y, 0.16 * (i as f32 * 2.1).sin()];
        let lit = !top.hits.is_empty() || top.below.iter().any(|b| !b.hits.is_empty());
        let share = room / n;
        c.way(share * 12 / 100, [middle[0] + side * 0.26, middle[1], middle[2]], [at[0] - side * 0.18, at[1], at[2]], if lit { 0.75 } else { 0.22 });
        let size = (0.34 - 0.012 * n as f32).max(0.24);
        c.folder(share * 38 / 100, at, size, if lit { 0.72 } else { 0.3 });
        c.dust(((top.files as f32).sqrt() * 2.) as usize % (share * 8 / 100 + 1), at, size * 0.8, 0.25);
        labels.push(json!({"name":top.name,"path":top.path,"at":[at[0], at[1] - size * 0.36 - 0.075, at[2]],"hits":top.hits.len() + top.below.iter().map(|b| b.hits.len()).sum::<usize>(),"files":top.files,"level":1}));
        for (k, id) in top.hits.iter().take(5).enumerate() {
            let p = [at[0] - size * 0.42 + 0.08 * k as f32, at[1] + size * 0.36 + 0.07, at[2] + 0.03];
            c.sheet(170, p, 0.06, 0.082, 1., 0.);
            spots.insert(id.to_string(), json!(p));
        }
        let fan = top.below.iter().enumerate().filter(|(k, b)| *k < 4 || !b.hits.is_empty()).map(|x| x.1).take(6).collect::<Vec<_>>();
        let m = fan.len().max(1);
        for (k, b) in fan.iter().enumerate() {
            let turn = if m == 1 { 0. } else { (k as f32 / (m - 1) as f32 - 0.5) * PI * 0.66 };
            let far = (reach - at[0].abs() - if top.below.iter().any(|b| !b.hits.is_empty()) { 0.48 } else { 0.24 }).clamp(0.3, 0.9);
            let q: P3 = [at[0] + side * far * turn.cos(), (at[1] + 0.42 * turn.sin()).clamp(-0.9, 0.98), at[2] + 0.12 * (k as f32 * 1.7).cos()];
            let lit = !b.hits.is_empty();
            c.way(share * 12 / 100 / m, [at[0] + side * size * 0.55, at[1], at[2]], q, if lit { 0.7 } else { 0.16 });
            c.folder(share * 30 / 100 / m, q, 0.15 + 0.03 * ((b.files as f32).ln_1p() / 8.).min(1.), if lit { 0.8 } else { 0.24 });
            if lit || k < 3 {
                labels.push(json!({"name":b.name,"path":b.path,"at":[q[0], q[1] - 0.13, q[2]],"hits":b.hits.len(),"files":b.files,"level":2}))
            }
            for (j, id) in b.hits.iter().take(6).enumerate() {
                let p = [q[0] + side * (0.15 + 0.075 * (j / 2) as f32), q[1] + 0.05 - 0.1 * (j % 2) as f32, q[2] + 0.03];
                c.sheet(170, p, 0.052, 0.072, 1., 0.);
                spots.insert(id.to_string(), json!(p));
            }
        }
    }
    Ok(json!({"points":c.pack(wide),"wide":wide,"labels":labels,"spots":spots}))
}

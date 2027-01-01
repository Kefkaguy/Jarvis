//! What is known: files, and whatever else Jarvis lays down here (memories, conversations, projects, days). One list, one search.
use crate::{read, words::{self, DIM, Place, Words}};
use anyhow::Result;
use rusqlite::{Connection, OptionalExtension, params};
use serde_json::{Value as V, json};
use std::{collections::{HashMap, HashSet}, path::Path, sync::{Arc, RwLock}};

/// Letters in one part of a text. Every part has a place of its own, so a detail deep inside still counts.
const PART: usize = 700;

/// The index holds nothing that cannot be read again. So one that cannot be opened is thrown away and made anew.
pub fn sound(path: &Path) {
    let whole = Connection::open(path).and_then(|db| db.query_row("SELECT count(*) FROM sqlite_master", [], |r| r.get::<_, i64>(0))).is_ok();
    if !whole {
        for tail in ["", "-wal", "-shm"] {
            let _ = std::fs::remove_file(format!("{}{tail}", path.display()));
        }
    }
}
pub fn open(path: &Path) -> Result<Connection> {
    let db = Connection::open(path)?;
    db.busy_timeout(std::time::Duration::from_secs(20))?;
    db.execute_batch(
        "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA secure_delete=ON; PRAGMA cache_size=-4000;
        CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, source TEXT, key TEXT, name TEXT, folder TEXT, kind TEXT, size INTEGER, at INTEGER, state INTEGER, body TEXT, UNIQUE(source,key));
        CREATE INDEX IF NOT EXISTS by_folder ON items(source,folder);
        CREATE INDEX IF NOT EXISTS by_time ON items(source,at);
        CREATE INDEX IF NOT EXISTS by_state ON items(source,state,at);
        CREATE VIRTUAL TABLE IF NOT EXISTS find USING fts5(name,body,content='',contentless_delete=1,tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE IF NOT EXISTS places(id INTEGER, part INTEGER, at BLOB, PRIMARY KEY(id,part)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS touched(at INTEGER, id INTEGER);
        CREATE INDEX IF NOT EXISTS touched_at ON touched(at);",
    )?;
    // Names in small letters, so that a part of one is found in any alphabet. Indexes from before get it now.
    let has: bool = db.query_row("SELECT EXISTS(SELECT 1 FROM pragma_table_info('items') WHERE name='low')", [], |r| r.get(0))?;
    if !has {
        let tx = db.unchecked_transaction()?;
        db.execute_batch("ALTER TABLE items ADD COLUMN low TEXT; UPDATE items SET state=0 WHERE source='file' AND kind='archive';")?;
        let all: Vec<(i64, String)> = db.prepare("SELECT id,name FROM items")?.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?.collect::<rusqlite::Result<_>>()?;
        for (id, name) in all {
            db.prepare_cached("UPDATE items SET low=? WHERE id=?")?.execute(params![name.to_lowercase(), id])?;
        }
        tx.commit()?;
    }
    Ok(db)
}
/// "C:\\" ends with a stroke, all other folders do not.
pub fn below(root: &str) -> String {
    format!("{}\\", root.trim_end_matches('\\'))
}

/// All places in one block of memory. Fifty thousand of them are compared in a few thousandths of a second.
#[derive(Default)]
pub struct Places {
    owner: Vec<(i64, u32)>,
    at: Vec<i8>,
}
impl Places {
    pub fn load(db: &Connection) -> Result<Self> {
        let mut all = Self::default();
        let mut q = db.prepare("SELECT id,part,at FROM places ORDER BY id,part")?;
        let mut rows = q.query([])?;
        while let Some(r) = rows.next()? {
            let v = r.get_ref(2)?.as_blob()?;
            if v.len() == DIM {
                all.owner.push((r.get(0)?, r.get(1)?));
                all.at.extend(v.iter().map(|b| *b as i8));
            }
        }
        Ok(all)
    }
    pub fn leave_out(&mut self, ids: &HashSet<i64>) {
        let mut to = 0;
        for from in 0..self.owner.len() {
            if !ids.contains(&self.owner[from].0) {
                self.owner[to] = self.owner[from];
                self.at.copy_within(from * DIM..(from + 1) * DIM, to * DIM);
                to += 1;
            }
        }
        self.owner.truncate(to);
        self.at.truncate(to * DIM);
    }
    fn add(&mut self, id: i64, part: u32, at: &Place) {
        self.owner.push((id, part));
        self.at.extend_from_slice(at);
    }
    fn of(&self, id: i64) -> Option<Place> {
        words::middle(self.owner.iter().zip(self.at.chunks_exact(DIM)).filter(|(o, _)| o.0 == id).map(|(_, p)| p))
    }
    pub fn place_of(&self, id: i64) -> Option<Place> {
        self.of(id)
    }
    /// The best part of everything that lies near enough.
    fn nearest(&self, to: &Place, least: f32) -> HashMap<i64, (f32, u32)> {
        let mut best: HashMap<i64, (f32, u32)> = HashMap::new();
        for ((id, part), p) in self.owner.iter().zip(self.at.chunks_exact(DIM)) {
            let s = words::near(to, p);
            if s >= least {
                let b = best.entry(*id).or_insert((s, *part));
                if s > b.0 {
                    *b = (s, *part)
                }
            }
        }
        best
    }
}

#[derive(Clone)]
pub struct Shared {
    pub words: Arc<RwLock<Option<Words>>>,
    pub places: Arc<RwLock<Places>>,
}

/// "MyGame_final-v2.rbxl" speaks of my, game, final and v2.
pub fn spoken(name: &str) -> String {
    let (mut out, mut before) = (String::new(), ' ');
    for c in name.chars() {
        if c.is_uppercase() && before.is_lowercase() || c.is_numeric() != before.is_numeric() && before.is_alphanumeric() && c.is_alphanumeric() {
            out.push(' ');
        }
        out.push(if c.is_alphanumeric() { c } else { ' ' });
        before = c;
    }
    out
}
fn parts(body: &str) -> Vec<&str> {
    let mut out = vec![];
    let (mut from, mut n) = (0, 0);
    for (i, c) in body.char_indices() {
        n += 1;
        if n >= PART && c == ' ' || n >= PART + 90 {
            out.push(&body[from..i]);
            (from, n) = (i, 0);
        }
    }
    if body.len() > from {
        out.push(&body[from..]);
    }
    out
}

pub struct Item<'a> {
    pub source: &'a str,
    pub key: &'a str,
    pub name: &'a str,
    pub folder: &'a str,
    pub kind: &'a str,
    pub size: i64,
    pub at: i64,
    /// 0 when its inside still has to be read.
    pub state: i64,
}
pub fn put(db: &Connection, item: &Item, body: &str) -> Result<i64> {
    db.prepare_cached(
        "INSERT INTO items(source,key,name,folder,kind,size,at,state,body,low) VALUES(?,?,?,?,?,?,?,?,?,?)
         ON CONFLICT(source,key) DO UPDATE SET name=excluded.name,folder=excluded.folder,kind=excluded.kind,size=excluded.size,at=excluded.at,state=excluded.state,body=excluded.body,low=excluded.low",
    )?
    .execute(params![item.source, item.key, item.name, item.folder, item.kind, item.size, item.at, item.state, body, item.name.to_lowercase()])?;
    let id = db.prepare_cached("SELECT id FROM items WHERE source=? AND key=?")?.query_row([item.source, item.key], |r| r.get(0))?;
    let last = item.folder.rsplit(['\\', '/']).next().unwrap_or_default();
    db.prepare_cached("INSERT OR REPLACE INTO find(rowid,name,body) VALUES(?,?,?)")?.execute(params![id, format!("{} {}", item.name, spoken(item.name)), format!("{} {body}", spoken(last))])?;
    Ok(id)
}
/// Gives something its places. The first speaks of the name and the beginning together.
pub fn settle(db: &Connection, with: &Shared, id: i64, name: &str, folder: &str, body: &str, replace: bool) -> Result<()> {
    let words = with.words.read().unwrap();
    let Some(words) = words.as_ref() else { return Ok(()) };
    if replace && db.prepare_cached("DELETE FROM places WHERE id=?")?.execute([id])? > 0 {
        with.places.write().unwrap().leave_out(&HashSet::from([id]));
    }
    let last = folder.rsplit(['\\', '/']).next().unwrap_or_default();
    let title = format!("{} {}", spoken(name), spoken(last));
    let mut cut = parts(body);
    // A program says at its beginning what it is. With a whole PC of them, every further part would only cost memory.
    if kind_of(name).0 == "code" {
        cut.truncate(1)
    }
    let texts = std::iter::once(format!("{title} {}", cut.first().unwrap_or(&""))).chain(cut.iter().skip(1).map(|p| p.to_string()));
    for (n, text) in texts.enumerate() {
        if let Some(at) = words.place(&text) {
            db.prepare_cached("INSERT OR REPLACE INTO places VALUES(?,?,?)")?.execute(params![id, n as u32, at.iter().map(|v| *v as u8).collect::<Vec<_>>()])?;
            with.places.write().unwrap().add(id, n as u32, &at);
        }
    }
    Ok(())
}
pub fn forget(db: &Connection, with: &Shared, ids: &[i64]) -> Result<()> {
    for id in ids {
        db.prepare_cached("DELETE FROM items WHERE id=?")?.execute([id])?;
        db.prepare_cached("DELETE FROM find WHERE rowid=?")?.execute([id])?;
        db.prepare_cached("DELETE FROM places WHERE id=?")?.execute([id])?;
        db.prepare_cached("DELETE FROM touched WHERE id=?")?.execute([id])?;
    }
    with.places.write().unwrap().leave_out(&ids.iter().copied().collect());
    Ok(())
}

#[derive(Default)]
pub struct Wish {
    pub texts: Vec<String>,
    /// What it is called, or a part of that, the likeliest way of writing first. Then only names count.
    pub names: Vec<String>,
    pub sources: Vec<String>,
    pub kinds: Vec<String>,
    pub folder: String,
    pub since: i64,
    pub until: i64,
    pub like: i64,
    pub most: usize,
    pub least: f32,
}
struct Row {
    source: String,
    key: String,
    name: String,
    folder: String,
    kind: String,
    size: i64,
    at: i64,
    body: String,
}
fn row(db: &Connection, id: i64) -> Result<Option<Row>> {
    Ok(db
        .prepare_cached("SELECT source,key,name,folder,kind,size,at,body FROM items WHERE id=?")?
        .query_row([id], |r| Ok(Row { source: r.get(0)?, key: r.get(1)?, name: r.get(2)?, folder: r.get(3)?, kind: r.get(4)?, size: r.get(5)?, at: r.get(6)?, body: r.get(7)? }))
        .optional()?)
}
fn tokens(text: &str) -> Vec<String> {
    let mut all: Vec<String> = spoken(text).split_whitespace().map(str::to_lowercase).filter(|t| t.chars().count() > 1 || t.chars().all(char::is_numeric)).collect();
    all.sort();
    all.dedup();
    all
}
/// A word may end differently in the text: "tax" finds "taxes", "договор" finds "договора".
fn holds(text: &[String], word: &str) -> f32 {
    let stem: String = if word.chars().count() > 5 { word.chars().take(word.chars().count() - 1).collect() } else { word.to_owned() };
    text.iter().map(|t| if t == word { 1. } else if t.starts_with(&stem) { 0.85 } else { 0. }).fold(0., f32::max)
}
/// How well a name is the one that was remembered. 0: not at all.
fn called(low: &str, wanted: &str) -> f32 {
    let stem = low.rsplit_once('.').map_or(low, |n| n.0);
    let Some(at) = low.find(wanted) else { return 0. };
    let share = wanted.len() as f32 / low.len().max(1) as f32;
    if low == wanted {
        3.
    } else if stem == wanted {
        2.7
    } else if at == 0 {
        2. + 0.4 * share
    } else if !low[..at].chars().next_back().is_some_and(char::is_alphanumeric) {
        1.6 + 0.3 * share
    } else {
        1.2 + 0.3 * share
    }
}
/// Pairs of letters two names have in common, for a name that was remembered or typed with a mistake.
fn alike(a: &str, b: &str) -> f32 {
    let pairs = |t: &str| t.chars().zip(t.chars().skip(1)).collect::<Vec<_>>();
    let (x, mut y) = (pairs(a), pairs(b));
    let whole = (x.len() + y.len()).max(1) as f32;
    let same = x.iter().filter(|p| y.iter().position(|q| q == *p).map(|i| y.swap_remove(i)).is_some()).count();
    2. * same as f32 / whole
}
fn fits(wish: &Wish, kind: &str, folder: &str, at: i64) -> bool {
    (wish.kinds.is_empty() || wish.kinds.iter().any(|k| k == kind)) && at >= wish.since && (wish.until == 0 || at <= wish.until) && (wish.folder.is_empty() || folder == wish.folder || folder.starts_with(&below(&wish.folder)))
}
/// Everything that is called so. When nothing is, the names that come close, and they say so.
fn named(db: &Connection, wish: &Wish) -> Result<Vec<V>> {
    let wanted: Vec<String> = wish.names.iter().map(|n| n.trim().to_lowercase()).filter(|n| !n.is_empty()).collect();
    let now = chrono::Local::now().timestamp();
    let (mut found, mut close): (Vec<(f32, i64)>, Vec<(f32, i64)>) = (vec![], vec![]);
    let mut q = db.prepare_cached("SELECT id,low,kind,folder,at FROM items WHERE source='file'")?;
    let mut rows = q.query([])?;
    while let Some(r) = rows.next()? {
        let low = r.get_ref(1)?.as_str().unwrap_or("");
        let best = wanted.iter().enumerate().map(|(i, w)| called(low, w) - 0.25 * i as f32).fold(0., f32::max);
        let near = if best <= 0. && found.is_empty() && wanted[0].chars().count() > 3 { alike(low.rsplit_once('.').map_or(low, |n| if wanted[0].contains('.') { low } else { n.0 }), &wanted[0]) } else { 0. };
        if (best <= 0. && near < 0.62) || !fits(wish, r.get_ref(2)?.as_str()?, r.get_ref(3)?.as_str()?, r.get(4)?) {
            continue;
        }
        // Of two that are called the same the one is meant that was used last, and that lies nearer to the top.
        let (age, deep) = (((now - r.get::<_, i64>(4)?).max(0) as f32) / 86400., r.get_ref(3)?.as_str()?.matches('\\').count() as f32);
        let extra = 0.12 * (-age / 60.).exp() + 0.12 / (1. + deep);
        if best > 0. { found.push((best + extra, r.get(0)?)) } else { close.push((near + extra, r.get(0)?)) }
    }
    let why = if found.is_empty() { "close" } else { "name" };
    let mut list = if found.is_empty() { close } else { found };
    list.sort_by(|a, b| b.0.total_cmp(&a.0));
    // The exact name leaves the ones that only hold it far behind.
    let bar = list.first().map_or(0., |f| if why == "close" { f.0 - 0.15 } else if f.0 >= 2.5 { f.0 - 1.1 } else { 0. });
    let most = if why == "close" { 8 } else { wish.most.clamp(1, 200) };
    let mut out = vec![];
    for (score, id) in list.into_iter().filter(|f| f.0 >= bar).take(most) {
        if let Some(r) = row(db, id)? {
            out.push(json!({"id":id,"source":r.source,"key":r.key,"name":r.name,"folder":r.folder,"kind":r.kind,"size":r.size,"at":r.at,"score":(score*100.).round()/100.,"match":why,"text":""}))
        }
    }
    Ok(out)
}
pub fn search(db: &Connection, with: &Shared, wish: &Wish) -> Result<Vec<V>> {
    if wish.names.iter().any(|n| !n.trim().is_empty()) {
        return named(db, wish);
    }
    let places = with.places.read().unwrap();
    let mut near: HashMap<i64, (f32, u32)> = HashMap::new();
    if wish.like > 0 {
        if let Some(p) = places.of(wish.like) {
            near = places.nearest(&p, 0.3);
            near.remove(&wish.like);
        }
    }
    if let Some(words) = with.words.read().unwrap().as_ref() {
        for p in wish.texts.iter().filter_map(|t| words.place(t)) {
            for (id, found) in places.nearest(&p, 0.22) {
                let b = near.entry(id).or_insert(found);
                if found.0 > b.0 {
                    *b = found
                }
            }
        }
    }
    drop(places);
    let sets: Vec<Vec<String>> = wish.texts.iter().map(|t| tokens(t)).filter(|t| !t.is_empty()).collect();
    let mut worded: HashSet<i64> = HashSet::new();
    for set in &sets {
        let asked = set.iter().map(|t| format!("\"{t}\"*")).collect::<Vec<_>>().join(" OR ");
        let mut q = db.prepare_cached("SELECT rowid FROM find WHERE find MATCH ? ORDER BY bm25(find,8.0,1.0) LIMIT 300")?;
        for id in q.query_map([asked], |r| r.get::<_, i64>(0))? {
            worded.insert(id?);
        }
    }
    // The words as they stand in a name count also when a thousand other files speak of the same.
    for t in wish.texts.iter().map(|t| t.trim().to_lowercase()).filter(|t| t.chars().count() > 2) {
        let mut q = db.prepare_cached("SELECT id FROM items WHERE instr(low,?)>0 ORDER BY length(low) LIMIT 200")?;
        for id in q.query_map([t], |r| r.get::<_, i64>(0))? {
            worded.insert(id?);
        }
    }
    let mut close: Vec<_> = near.iter().map(|(id, n)| (*id, n.0)).collect();
    close.sort_by(|a, b| b.1.total_cmp(&a.1));
    let mut ids: Vec<i64> = close.iter().take(if wish.kinds.is_empty() && wish.folder.is_empty() && wish.since == 0 { 400 } else { 4000 }).map(|c| c.0).collect();
    ids.extend(worded.iter().filter(|id| !near.contains_key(id)));
    // Only a time or a kind was given: then the newest come first.
    let open = sets.is_empty() && wish.like == 0;
    if open {
        let mut q = db.prepare_cached("SELECT id FROM items WHERE at>=? AND (?2='' OR instr(?2,'|'||source||'|')>0) ORDER BY at DESC LIMIT 3000")?;
        ids = q.query_map(params![wish.since, if wish.sources.is_empty() { String::new() } else { format!("|{}|", wish.sources.join("|")) }], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
    }
    let now = chrono::Local::now().timestamp();
    let mut found = vec![];
    for id in ids {
        let Some(r) = row(db, id)? else { continue };
        if !wish.sources.is_empty() && !wish.sources.contains(&r.source)
            || !fits(wish, &r.kind, &r.folder, r.at)
        {
            continue;
        }
        let (sense, part) = near.get(&id).copied().unwrap_or((0., 0));
        let (mut score, mut why) = (if open { 0.5 } else { sense * 0.78 }, if open { "time" } else { "meaning" });
        if !sets.is_empty() {
            let (name, body) = (tokens(&format!("{} {}", r.name, r.folder.rsplit(['\\', '/']).next().unwrap_or_default())), tokens(&r.body));
            let full = |text: &[String]| sets.iter().map(|s| s.iter().map(|w| holds(text, w)).sum::<f32>() / s.len() as f32).fold(0., f32::max);
            let (in_name, in_body) = (full(&name), full(&body));
            score += 0.5 * in_name * in_name + 0.24 * in_body * in_body;
            if in_name > 0.6 {
                why = "name"
            } else if in_body > 0.7 {
                why = "words"
            }
        }
        score += 0.05 * (-((now - r.at).max(0) as f32) / 86400. / 60.).exp();
        if score >= wish.least {
            found.push((score, id, part, why, r));
        }
    }
    found.sort_by(|a, b| if open { b.4.at.cmp(&a.4.at) } else { b.0.total_cmp(&a.0) });
    // What is far behind the best only fills the list.
    let bar = found.first().map_or(0., |f| f.0 * 0.55);
    let mut twins = HashSet::new();
    Ok(found
        .into_iter()
        .filter(|f| f.0 >= bar && twins.insert((f.4.name.clone(), f.4.size, f.4.body.len())))
        .take(wish.most.clamp(1, 200))
        .map(|(score, id, part, why, r)| json!({"id":id,"source":r.source,"key":r.key,"name":r.name,"folder":r.folder,"kind":r.kind,"size":r.size,"at":r.at,"score":(score*100.).round()/100.,"match":why,"text":extract(&r.body,part as usize,&sets)}))
        .collect())
}
/// The place in the text that speaks of it.
fn extract(body: &str, part: usize, sets: &[Vec<String>]) -> String {
    let cut = parts(body);
    let words = sets.iter().flatten().filter(|w| w.chars().count() > 2).collect::<Vec<_>>();
    let hit = |p: &str| words.iter().filter(|w| tokens(p).contains(w)).count();
    let text = cut.iter().enumerate().max_by_key(|(i, p)| (hit(p), (*i == part) as usize)).map_or("", |(_, p)| *p).trim();
    let low = text.to_lowercase();
    let from = words.iter().filter_map(|w| low.find(w.as_str())).min().unwrap_or(0);
    let start = text.char_indices().map(|(i, _)| i).filter(|i| *i <= from.saturating_sub(60)).next_back().unwrap_or(0);
    let start = if start == 0 { 0 } else { text[start..].find(' ').map_or(start, |i| start + i + 1) };
    let out: String = text[start..].chars().take(190).collect();
    format!("{}{}", if start > 0 { "… " } else { "" }, out)
}
/// Files in `source` that are known, for comparing with the disk.
pub fn known(db: &Connection) -> Result<HashMap<String, (i64, i64, i64)>> {
    let mut q = db.prepare("SELECT key,id,size,at FROM items WHERE source='file'")?;
    Ok(q.query_map([], |r| Ok((r.get(0)?, (r.get(1)?, r.get(2)?, r.get(3)?))))?.collect::<rusqlite::Result<_>>()?)
}
pub fn kind_of(name: &str) -> (&'static str, String) {
    // only files are asked here, folders carry their kind from the disk
    let ext = name.rsplit_once('.').map_or(String::new(), |e| e.1.to_lowercase());
    (read::kind(&ext), ext)
}

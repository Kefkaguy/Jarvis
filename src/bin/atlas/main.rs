//! The map of everything Jarvis may know on this PC: files in the allowed folders, memories, conversations, projects and days.
//! One JSON line in, one out. No network. Only its own database is ever written.
mod crawl;
mod disk;
mod read;
mod shape;
mod store;
mod words;
use anyhow::{Result, bail};
use crawl::{Order, Progress};
use rusqlite::{Connection, params};
use serde_json::{Value as V, json};
use std::{
    io::{self, BufRead, Write},
    path::{Path, PathBuf},
    sync::{Arc, RwLock, atomic::Ordering::Relaxed, mpsc},
};
use store::{Item, Places, Shared, Wish};

fn text<'a>(v: &'a V, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("").trim()
}
fn list(v: &V, k: &str) -> Vec<String> {
    v[k].as_array().map(|a| a.iter().filter_map(|x| x.as_str()).filter(|s| !s.is_empty()).map(str::to_owned).collect()).unwrap_or_default()
}
struct Atlas {
    db: Connection,
    with: Shared,
    table: PathBuf,
    progress: Arc<Progress>,
    tell: mpsc::Sender<Order>,
}
impl Atlas {
    /// The word table may arrive later, while he runs. Then everything gets its place afterwards.
    fn learn_words(&self) -> Result<()> {
        if self.with.words.read().unwrap().is_none() && self.table.exists() {
            *self.with.words.write().unwrap() = Some(words::Words::open(&self.table)?);
            if !self.db.query_row("SELECT EXISTS(SELECT 1 FROM places)", [], |r| r.get(0))? {
                self.db.execute("UPDATE items SET state=0 WHERE source='file'", [])?;
                let rest: Vec<(i64, String, String, String)> = self
                    .db
                    .prepare("SELECT id,name,folder,body FROM items WHERE source<>'file'")?
                    .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))?
                    .collect::<rusqlite::Result<_>>()?;
                for (id, name, folder, body) in rest {
                    store::settle(&self.db, &self.with, id, &name, &folder, &body, true)?
                }
                let _ = self.tell.send(Order::Look);
            }
        }
        Ok(())
    }
    fn request(&mut self, v: &V) -> Result<V> {
        self.learn_words()?;
        let db = &self.db;
        Ok(match text(v, "op") {
            "roots" => {
                if let Some(wanted) = v["set"].as_array() {
                    let wanted: Vec<String> = wanted.iter().filter_map(|x| x.as_str()).map(|s| s.replace('/', "\\").trim_end_matches('\\').to_owned()).map(|s| if s.len() == 2 { s + "\\" } else { s }).filter(|s| Path::new(s).is_dir()).collect();
                    let tx = db.unchecked_transaction()?;
                    db.execute("DELETE FROM roots", [])?;
                    for r in &wanted {
                        db.execute("INSERT OR IGNORE INTO roots VALUES(?)", [r])?;
                    }
                    tx.commit()?;
                    // What is no longer allowed is forgotten at once and not at the next round.
                    let gone: Vec<i64> = db
                        .prepare("SELECT id FROM items WHERE source='file' AND NOT EXISTS(SELECT 1 FROM roots r WHERE items.folder=r.path OR substr(items.folder,1,length(rtrim(r.path,'\\'))+1)=rtrim(r.path,'\\')||'\\')")?
                        .query_map([], |r| r.get(0))?
                        .collect::<rusqlite::Result<_>>()?;
                    for some in gone.chunks(500) {
                        let tx = db.unchecked_transaction()?;
                        store::forget(db, &self.with, some)?;
                        tx.commit()?;
                    }
                    self.tell.send(Order::Look)?;
                }
                let rows: Vec<V> = db
                    .prepare("SELECT path,(SELECT count(*) FROM items i WHERE i.source='file' AND i.kind<>'folder' AND (i.folder=path OR substr(i.folder,1,length(rtrim(path,'\\'))+1)=rtrim(path,'\\')||'\\')) FROM roots ORDER BY path")?
                    .query_map([], |r| Ok(json!({"path":r.get::<_, String>(0)?,"files":r.get::<_, i64>(1)?})))?
                    .collect::<rusqlite::Result<_>>()?;
                json!({"roots":rows})
            }
            "look" => {
                self.tell.send(Order::Look)?;
                json!({})
            }
            "state" => {
                let n = |q: &str| db.query_row(q, [], |r| r.get::<_, i64>(0)).unwrap_or(0);
                json!({"files":n("SELECT count(*) FROM items WHERE source='file' AND kind<>'folder'"),"folders":n("SELECT count(*) FROM items WHERE kind='folder'"),"read":n("SELECT count(*) FROM items WHERE source='file' AND body<>''"),"left":self.progress.left.load(Relaxed),
                    "busy":self.progress.busy.load(Relaxed),"meaning":self.with.words.read().unwrap().is_some(),"error":*self.progress.error.lock().unwrap()})
            }
            "put" => {
                // Everything that is no file: {source, key, name, text, at, kind, folder}
                let (source, key) = (text(v, "source"), text(v, "key"));
                if matches!(source, "" | "file") || key.is_empty() {
                    bail!("Nothing to lay down")
                }
                let (name, body, folder): (_, String, _) = (text(v, "name"), text(v, "text").chars().take(read::MOST).collect(), text(v, "folder"));
                let tx = db.unchecked_transaction()?;
                let id = store::put(db, &Item { source, key, name, folder, kind: text(v, "kind"), size: body.len() as i64, at: v["at"].as_i64().unwrap_or(0), state: 1 }, &body)?;
                store::settle(db, &self.with, id, name, folder, &body, true)?;
                tx.commit()?;
                json!({"id":id})
            }
            "drop" => {
                let (source, keys) = (text(v, "source"), list(v, "keys"));
                if matches!(source, "" | "file") {
                    bail!("Files are forgotten with their folder")
                }
                let ids: Vec<i64> = if keys.is_empty() {
                    db.prepare("SELECT id FROM items WHERE source=?")?.query_map([source], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?
                } else {
                    keys.iter().filter_map(|k| db.query_row("SELECT id FROM items WHERE source=? AND key=?", [source, k], |r| r.get(0)).ok()).collect()
                };
                let tx = db.unchecked_transaction()?;
                store::forget(db, &self.with, &ids)?;
                tx.commit()?;
                json!({"dropped":ids.len()})
            }
            "keys" => json!({"keys":db.prepare("SELECT key FROM items WHERE source=?")?.query_map([text(v, "source")], |r| r.get::<_, String>(0))?.collect::<rusqlite::Result<Vec<_>>>()?}),
            "search" => {
                let began = std::time::Instant::now();
                let like = match text(v, "like") {
                    "" => v["like"].as_i64().unwrap_or(0),
                    path => db.query_row("SELECT id FROM items WHERE source='file' AND key=?", [path], |r| r.get(0)).unwrap_or(0),
                };
                let found = store::search(db, &self.with, &Wish {
                    texts: list(v, "texts"),
                    names: list(v, "names"),
                    sources: list(v, "sources"),
                    kinds: list(v, "kinds"),
                    folder: text(v, "folder").to_owned(),
                    since: v["since"].as_i64().unwrap_or(0),
                    until: v["until"].as_i64().unwrap_or(0),
                    like,
                    most: v["most"].as_u64().unwrap_or(24) as usize,
                    least: v["least"].as_f64().unwrap_or(0.24) as f32,
                })?;
                json!({"found":found,"ms":began.elapsed().as_secs_f64() * 1000.})
            }
            "map" => {
                let ids: Vec<i64> = v["hits"].as_array().map(|a| a.iter().filter_map(V::as_i64).collect()).unwrap_or_default();
                if v["closed"] == true { shape::closed() } else { shape::open(db, &ids, text(v, "inside"), v["wide"].as_f64().unwrap_or(2.) as f32)? }
            }
            "inside" => {
                // What lies directly in a folder: its folders first, then the newest.
                let folder = text(v, "folder").replace('/', "\\");
                let folder = folder.trim_end_matches('\\');
                let kinds = list(v, "kinds");
                let rows: Vec<V> = db
                    .prepare("SELECT id,source,key,name,folder,kind,size,at FROM items WHERE source='file' AND rtrim(folder,'\\')=? ORDER BY kind<>'folder',at DESC LIMIT 1000")?
                    .query_map([folder], |r| {
                        Ok(json!({"id":r.get::<_, i64>(0)?,"source":r.get::<_, String>(1)?,"key":r.get::<_, String>(2)?,"name":r.get::<_, String>(3)?,"folder":r.get::<_, String>(4)?,"kind":r.get::<_, String>(5)?,"size":r.get::<_, i64>(6)?,"at":r.get::<_, i64>(7)?,"match":"name","text":"","score":1.}))
                    })?
                    .collect::<rusqlite::Result<_>>()?;
                json!({"found":rows.into_iter().filter(|r| kinds.is_empty() || kinds.iter().any(|k| r["kind"] == k.as_str())).collect::<Vec<_>>()})
            }
            "files" => {
                let mut rows = vec![];
                for id in v["ids"].as_array().into_iter().flatten().filter_map(V::as_i64) {
                    if let Ok(r) = db.query_row("SELECT key,name,folder,kind,size,at FROM items WHERE id=? AND source='file'", [id], |r| {
                        Ok(json!({"id":id,"key":r.get::<_, String>(0)?,"name":r.get::<_, String>(1)?,"folder":r.get::<_, String>(2)?,"kind":r.get::<_, String>(3)?,"size":r.get::<_, i64>(4)?,"at":r.get::<_, i64>(5)?}))
                    }) {
                        rows.push(r)
                    }
                }
                json!({"found":rows})
            }
            "projects" => json!({"found":crawl::projects(db, v["since"].as_i64().unwrap_or(0))?}),
            "touched" => {
                // What was worked on in a time: folder, files and how often
                let rows: Vec<V> = db
                    .prepare("SELECT i.key,i.name,i.folder,count(*),max(t.at),i.id,i.kind,i.size FROM touched t JOIN items i ON i.id=t.id WHERE t.at>=? AND t.at<? GROUP BY i.id ORDER BY 5 DESC LIMIT 400")?
                    .query_map(params![v["since"].as_i64().unwrap_or(0), v["until"].as_i64().unwrap_or(i64::MAX)], |r| {
                        Ok(json!({"key":r.get::<_, String>(0)?,"name":r.get::<_, String>(1)?,"folder":r.get::<_, String>(2)?,"times":r.get::<_, i64>(3)?,"at":r.get::<_, i64>(4)?,"id":r.get::<_, i64>(5)?,"kind":r.get::<_, String>(6)?,"size":r.get::<_, i64>(7)?}))
                    })?
                    .collect::<rusqlite::Result<_>>()?;
                json!({"files":rows})
            }
            "whose" => {
                // The title of a window often holds the name of a file. Which one is it? The title itself is not kept.
                let title = text(v, "title").to_lowercase();
                let mut best: Option<(usize, String, String)> = None;
                let mut q = db.prepare_cached("SELECT name,key,folder FROM items WHERE source='file' AND id IN (SELECT id FROM touched) ORDER BY at DESC LIMIT 4000")?;
                for r in q.query_map([], |r| Ok((r.get::<_, String>(0)?.to_lowercase(), r.get::<_, String>(1)?, r.get::<_, String>(2)?)))? {
                    let (name, key, folder) = r?;
                    let stem = name.rsplit_once('.').map_or(name.as_str(), |n| n.0);
                    let weight = if title.contains(&name) { name.len() + 4 } else if stem.len() > 4 && edges(&title, stem) { stem.len() } else { 0 };
                    if weight > best.as_ref().map_or(5, |b| b.0) {
                        best = Some((weight, key, folder))
                    }
                }
                best.map_or(json!({}), |b| json!({"file":b.1,"folder":b.2}))
            }
            "web" => {
                // Which entries mean something near to each other: for each one its closest few.
                let sources = list(v, "sources");
                let places = self.with.places.read().unwrap();
                let mut all = vec![];
                for s in &sources {
                    let mut q = db.prepare_cached("SELECT id,key FROM items WHERE source=? ORDER BY at DESC LIMIT 500")?;
                    for r in q.query_map([s], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)))? {
                        let (id, key) = r?;
                        if let Some(p) = places.place_of(id) {
                            all.push((s.clone(), key, p))
                        }
                    }
                }
                let (least, most) = (v["least"].as_f64().unwrap_or(0.45) as f32, v["most"].as_u64().unwrap_or(3) as usize);
                let mut edges = vec![];
                for (i, a) in all.iter().enumerate() {
                    let mut near: Vec<(f32, usize)> = all.iter().enumerate().filter(|(j, _)| *j != i).map(|(j, b)| (words::near(&a.2, &b.2[..]), j)).filter(|n| n.0 >= least).collect();
                    near.sort_by(|x, y| y.0.total_cmp(&x.0));
                    for (s, j) in near.into_iter().take(most) {
                        if i < j || !edges.iter().any(|e: &(usize, usize, f32)| e.0 == j && e.1 == i) {
                            edges.push((i, j, s))
                        }
                    }
                }
                json!({"edges":edges.iter().map(|(i, j, s)| json!([format!("{} {}", all[*i].0, all[*i].1), format!("{} {}", all[*j].0, all[*j].1), s])).collect::<Vec<_>>()})
            }
            "alike" => {
                // How near each text lies to any of some others. Compares meanings, whatever the words or the language.
                let words = self.with.words.read().unwrap();
                let Some(words) = words.as_ref() else { return Ok(json!({"near":[]})) };
                let to: Vec<_> = list(v, "to").iter().filter_map(|t| words.place(t)).collect();
                let near: Vec<f32> = list(v, "texts").iter().map(|t| words.place(t).map_or(0., |p| to.iter().map(|q| words::near(q, &p[..])).fold(0., f32::max))).collect();
                json!({"near":near})
            }
            "clear" => {
                db.execute_batch("BEGIN;DELETE FROM items;DELETE FROM find;DELETE FROM places;DELETE FROM touched;DELETE FROM roots;COMMIT;VACUUM;")?;
                *self.with.places.write().unwrap() = Places::default();
                json!({})
            }
            _ => bail!("Unknown wish"),
        })
    }
}
fn edges(text: &str, word: &str) -> bool {
    text.match_indices(word).any(|(i, w)| {
        !text[..i].chars().next_back().is_some_and(char::is_alphanumeric) && !text[i + w.len()..].chars().next().is_some_and(char::is_alphanumeric)
    })
}
fn main() -> Result<()> {
    let args: Vec<PathBuf> = std::env::args_os().skip(1).map(PathBuf::from).collect();
    if args.first().is_some_and(|a| a.as_os_str() == "--pack") && args.len() == 4 {
        return words::pack(&args[1], &args[2], &args[3]);
    }
    // Two slow walks over the disk. Each is a process of its own, so that searching never waits for them.
    match (args.first().and_then(|a| a.to_str()), args.get(1)) {
        (Some("--space"), Some(root)) => return disk::space(root),
        (Some("--twins"), Some(db)) => return disk::twins(db),
        _ => {}
    }
    let [file, table] = args.as_slice() else { bail!("atlas DATABASE WORDS, or atlas --pack MODEL VOCABULARY WORDS") };
    std::panic::set_hook(Box::new(|_| {})); // an odd PDF is no news
    store::sound(file);
    let db = store::open(file)?;
    let with = Shared { words: Arc::new(RwLock::new(None)), places: Arc::new(RwLock::new(Places::load(&db)?)) };
    let (tell, orders) = mpsc::channel();
    let progress = Arc::new(Progress::default());
    crawl::start(file.clone(), with.clone(), progress.clone(), tell.clone(), orders);
    let mut atlas = Atlas { db, with, table: table.clone(), progress, tell };
    let _ = atlas.tell.send(Order::Look);
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let answer = serde_json::from_str::<V>(&line?).map_err(anyhow::Error::from).and_then(|v| atlas.request(&v));
        writeln!(out, "{}", answer.unwrap_or_else(|e| json!({"error":e.to_string()})))?;
        out.flush()?;
    }
    Ok(())
}

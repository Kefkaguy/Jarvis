//! Goes through the allowed folders in the background: first names and dates, which takes seconds, then what is written inside, newest first.
//! Afterwards Windows tells what changed, so the disk is not searched again and again.
use crate::{read, store::{self, Item, Shared}};
use anyhow::Result;
use notify::{RecursiveMode, Watcher};
use rusqlite::{Connection, params};
use std::{
    collections::{HashMap, HashSet, VecDeque},
    fs,
    path::{Path, PathBuf},
    sync::{Arc, Mutex, atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed}, mpsc},
    time::{Duration, Instant, UNIX_EPOCH},
};

#[derive(Default)]
pub struct Progress {
    pub busy: AtomicBool,
    pub left: AtomicUsize,
    pub error: Mutex<String>,
}
pub enum Order {
    Look,
    Changed(PathBuf),
}

/// Folders that machines fill. Nobody looks for anything in them, and they hold more files than all the others together.
fn machine(name: &str) -> bool {
    name.starts_with(['.', '$', '~'])
        || matches!(name, "node_modules" | "__pycache__" | "site-packages" | "target" | "venv" | "env" | "appdata" | "obj" | "vendor" | "bower_components" | "system volume information" | "graphify-out" | "intermediate" | "deriveddatacache")
}
/// How much of a place is looked at. On a whole disk the parts that belong to Windows are left out, and of the installed programs only the folders are known by name.
#[derive(PartialEq, Clone, Copy)]
enum Reach {
    All,
    Names,
    Nothing,
}
fn reach(path: &Path) -> Reach {
    let parts: Vec<String> = path.components().filter_map(|c| if let std::path::Component::Normal(n) = c { Some(n.to_string_lossy().to_lowercase()) } else { None }).collect();
    match parts.first().map(String::as_str) {
        Some("windows" | "programdata" | "recovery" | "perflogs" | "msocache" | "boot" | "efi" | "windows.old" | "onedrivetemp") => Reach::Nothing,
        Some("program files" | "program files (x86)") => if parts.len() <= 3 { Reach::Names } else { Reach::Nothing },
        _ => Reach::All,
    }
}
#[cfg(windows)]
pub fn marks(m: &fs::Metadata) -> u32 {
    std::os::windows::fs::MetadataExt::file_attributes(m)
}
#[cfg(not(windows))]
pub fn marks(_: &fs::Metadata) -> u32 {
    0
}
const HIDDEN: u32 = 0x2 | 0x4;
/// Only a sign of it is on this disk. Reading would fetch it.
pub const IN_THE_CLOUD: u32 = 0x1000 | 0x40000 | 0x400000;

fn when(m: &fs::Metadata) -> i64 {
    m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs() as i64)
}
/// Notes one file. Its inside is left for later.
fn note(db: &Connection, path: &Path, m: &fs::Metadata, before: Option<&(i64, i64, i64)>) -> Result<bool> {
    let (size, at) = (if m.is_dir() { 0 } else { m.len() as i64 }, when(m));
    // The time of a folder changes with everything in it, and that is no news.
    if before.is_some_and(|b| m.is_dir() || b.1 == size && b.2 == at) {
        return Ok(false);
    }
    let (Some(key), Some(name), Some(folder)) = (path.to_str(), path.file_name().and_then(|n| n.to_str()), path.parent().and_then(|p| p.to_str())) else { return Ok(false) };
    if name.starts_with("~$") || name.eq_ignore_ascii_case("desktop.ini") || name.eq_ignore_ascii_case("thumbs.db") {
        return Ok(false);
    }
    let kind = if m.is_dir() { "folder" } else { store::kind_of(name).0 };
    let id = store::put(db, &Item { source: "file", key, name, folder, kind, size, at, state: 0 }, "")?;
    let now = chrono::Local::now().timestamp();
    if !m.is_dir() && (before.is_some() || now - at < 86400 * 30) {
        db.prepare_cached("INSERT INTO touched VALUES(?,?)")?.execute(params![at.min(now), id])?;
    }
    Ok(true)
}
fn walk(db: &Connection, with: &Shared, roots: &[PathBuf], stop: &AtomicBool) -> Result<()> {
    let known = store::known(db)?;
    let (mut seen, mut todo) = (HashSet::new(), roots.iter().cloned().collect::<VecDeque<_>>());
    let mut out_of_reach = vec![];
    let mut tx = db.unchecked_transaction()?;
    let (mut n, mut visited) = (0, HashSet::new());
    while let Some(folder) = todo.pop_front() {
        if stop.load(Relaxed) {
            return Ok(());
        }
        if !visited.insert(folder.clone()) {
            continue;
        }
        let Ok(list) = fs::read_dir(&folder) else {
            out_of_reach.push(folder);
            continue;
        };
        for e in list.flatten() {
            let (Ok(m), name) = (e.metadata(), e.file_name().to_string_lossy().to_lowercase()) else { continue };
            if m.file_type().is_symlink() || marks(&m) & HIDDEN != 0 {
                continue;
            }
            let path = e.path();
            if m.is_dir() {
                if !machine(&name) && reach(&path) != Reach::Nothing && !path.join("pyvenv.cfg").exists() && !path.join("CACHEDIR.TAG").exists() {
                    if let Some(key) = path.to_str() {
                        n += note(db, &path, &m, known.get(key))? as usize;
                        seen.insert(key.to_owned());
                    }
                    todo.push_back(path)
                }
                continue;
            }
            if reach(&path) != Reach::All {
                continue;
            }
            let Some(key) = path.to_str() else { continue };
            n += note(db, &path, &m, known.get(key))? as usize;
            seen.insert(key.to_owned());
            if n > 0 && n % 800 == 0 {
                tx.commit()?;
                tx = db.unchecked_transaction()?;
                n += 1;
            }
        }
    }
    tx.commit()?;
    // A folder that could not be opened this time is no reason to forget it.
    let gone: Vec<i64> = known.iter().filter(|(k, _)| !seen.contains(*k) && !out_of_reach.iter().any(|f| Path::new(k).starts_with(f))).map(|(_, v)| v.0).collect();
    for some in gone.chunks(500) {
        let tx = db.unchecked_transaction()?;
        store::forget(db, with, some)?;
        tx.commit()?;
    }
    Ok(())
}
/// Reads what has not been read yet, in small bites and with pauses, so that nobody notices.
fn study(db: &Connection, with: &Shared, state: &Progress, stop: &AtomicBool, orders: &mpsc::Receiver<Order>, waiting: &mut Vec<Order>) -> Result<()> {
    loop {
        let some: Vec<(i64, String, String, String, i64)> = db
            .prepare_cached("SELECT id,key,name,folder,size FROM items WHERE source='file' AND state=0 ORDER BY at DESC LIMIT 60")?
            .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)))?
            .collect::<rusqlite::Result<_>>()?;
        state.left.store(db.query_row("SELECT count(*) FROM items WHERE source='file' AND state=0", [], |r| r.get(0))?, Relaxed);
        if some.is_empty() || stop.load(Relaxed) {
            return Ok(());
        }
        let began = Instant::now();
        let texts: Vec<_> = some
            .iter()
            .map(|(_, key, name, _, size)| {
                let (path, ext) = (Path::new(key), store::kind_of(name).1);
                let here = fs::metadata(path).is_ok_and(|m| m.is_file() && marks(&m) & IN_THE_CLOUD == 0);
                if here && *size > 0 && read::readable(&ext) && !read::secret(&name.to_lowercase(), &ext) { read::text(path, &ext, *size as u64) } else { String::new() }
            })
            .collect();
        let tx = db.unchecked_transaction()?;
        for ((id, _, name, folder, _), body) in some.iter().zip(&texts) {
            let last = folder.rsplit(['\\', '/']).next().unwrap_or_default();
            if !body.is_empty() {
                db.prepare_cached("INSERT OR REPLACE INTO find(rowid,name,body) VALUES(?,?,?)")?.execute(params![id, format!("{name} {}", store::spoken(name)), format!("{} {body}", store::spoken(last))])?;
            }
            db.prepare_cached("UPDATE items SET body=?,state=1 WHERE id=?")?.execute(params![body, id])?;
            store::settle(db, with, *id, name, folder, body, true)?;
        }
        tx.commit()?;
        std::thread::sleep(began.elapsed().min(Duration::from_millis(400)) / 2);
        if let Ok(o) = orders.try_recv() {
            waiting.push(o);
            if matches!(waiting.last(), Some(Order::Look)) {
                return Ok(());
            }
        }
    }
}
fn changed(db: &Connection, with: &Shared, roots: &[PathBuf], paths: HashSet<PathBuf>) -> Result<()> {
    let tx = db.unchecked_transaction()?;
    let mut paths: VecDeque<PathBuf> = paths.into_iter().collect();
    let mut n = 0;
    while let Some(path) = paths.pop_front() {
        let Some(root) = roots.iter().find(|r| path.starts_with(r)) else { continue };
        if path.strip_prefix(root)?.components().any(|c| machine(&c.as_os_str().to_string_lossy().to_lowercase())) {
            continue;
        }
        let key = path.to_string_lossy();
        match fs::metadata(&path) {
            Ok(m) if marks(&m) & HIDDEN == 0 && reach(&path) != Reach::Nothing && (m.is_dir() || reach(&path) == Reach::All) => {
                let before = db.query_row("SELECT id,size,at FROM items WHERE source='file' AND key=?", [&key], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?))).ok();
                // A folder that is new here came with everything in it, and Windows only tells of the folder.
                if note(db, &path, &m, before.as_ref())? && m.is_dir() && n < 20000 {
                    let within: Vec<_> = fs::read_dir(&path).into_iter().flatten().flatten().map(|e| e.path()).collect();
                    n += within.len();
                    paths.extend(within);
                }
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
                let inside = format!("{key}\\");
                let mut q = db.prepare_cached("SELECT id FROM items WHERE source='file' AND (key=?1 OR substr(key,1,length(?2))=?2)")?;
                let gone = q.query_map([key.as_ref(), &inside], |r| r.get(0))?.collect::<rusqlite::Result<Vec<i64>>>()?;
                store::forget(db, with, &gone)?;
            }
            _ => {}
        }
    }
    tx.commit()?;
    Ok(())
}
#[cfg(windows)]
fn modestly() {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetCurrentThread() -> isize;
        fn SetThreadPriority(t: isize, p: i32) -> i32;
    }
    unsafe { SetThreadPriority(GetCurrentThread(), 0x10000) }; // background: the disk and the processor belong to everybody else first
}
#[cfg(not(windows))]
fn modestly() {}

pub fn start(db: PathBuf, with: Shared, state: Arc<Progress>, tell: mpsc::Sender<Order>, orders: mpsc::Receiver<Order>) {
    std::thread::spawn(move || {
        modestly();
        let stop = AtomicBool::new(false);
        let Ok(db) = store::open(&db) else { return };
        let mut _watcher: Option<notify::RecommendedWatcher> = None; // it listens as long as it is held
        let (mut watched, mut looked): (Vec<PathBuf>, Option<Instant>) = (vec![], None);
        let mut waiting = vec![];
        loop {
            let order = if waiting.is_empty() { orders.recv_timeout(Duration::from_secs(6 * 3600)) } else { Ok(waiting.remove(0)) };
            if matches!(order, Err(mpsc::RecvTimeoutError::Disconnected)) {
                return;
            }
            let roots: Vec<PathBuf> = db
                .prepare("SELECT path FROM roots")
                .and_then(|mut q| q.query_map([], |r| r.get::<_, String>(0))?.collect::<rusqlite::Result<Vec<_>>>())
                .unwrap_or_default()
                .into_iter()
                .map(PathBuf::from)
                .collect();
            state.busy.store(true, Relaxed);
            let done = match order {
                Ok(Order::Changed(first)) => {
                    // Programs write a file in many small steps, so a moment is waited and everything taken together.
                    let (mut paths, until) = (HashSet::from([first]), Instant::now() + Duration::from_secs(4));
                    while let Ok(o) = orders.recv_timeout(until.saturating_duration_since(Instant::now())) {
                        match o {
                            Order::Changed(p) if paths.len() < 5000 => {
                                paths.insert(p);
                            }
                            Order::Changed(_) => {}
                            o => waiting.push(o),
                        }
                    }
                    changed(&db, &with, &roots, paths)
                }
                _ if looked.is_some_and(|l| l.elapsed() < Duration::from_secs(5)) && watched == roots => Ok(()),
                _ => {
                    if watched != roots {
                        let tell = tell.clone();
                        _watcher = notify::recommended_watcher(move |e: notify::Result<notify::Event>| {
                            if let Ok(e) = e {
                                if !e.kind.is_access() {
                                    // Windows itself writes all the time. That never reaches the queue.
                                    e.paths.into_iter().filter(|p| reach(p) != Reach::Nothing && !p.components().any(|c| machine(&c.as_os_str().to_string_lossy().to_lowercase()))).for_each(|p| drop(tell.send(Order::Changed(p))))
                                }
                            }
                        })
                        .ok();
                        if let Some(w) = _watcher.as_mut() {
                            roots.iter().for_each(|r| drop(w.watch(r, RecursiveMode::Recursive)))
                        }
                        watched = roots.clone();
                    }
                    let done = walk(&db, &with, &roots, &stop);
                    looked = Some(Instant::now());
                    done
                }
            }
            .and_then(|_| study(&db, &with, &state, &stop, &orders, &mut waiting));
            *state.error.lock().unwrap() = done.err().map_or(String::new(), |e| e.to_string());
            let _ = db.execute("DELETE FROM touched WHERE at<?", [chrono::Local::now().timestamp() - 86400 * 120]);
            state.busy.store(false, Relaxed);
        }
    });
}

/// Folders in which somebody works on one thing. Found by how the disk looks and not by what program made it.
pub fn projects(db: &Connection, since: i64) -> Result<Vec<serde_json::Value>> {
    let roots: Vec<String> = db.prepare("SELECT path FROM roots")?.query_map([], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
    let mut own: HashMap<String, (usize, usize)> = HashMap::new(); // files of its own, folders of its own
    let mut q = db.prepare("SELECT folder,count(*) FROM items WHERE source='file' AND kind<>'folder' GROUP BY folder")?;
    for r in q.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, usize>(1)?)))? {
        let (folder, n) = r?;
        own.entry(folder.clone()).or_default().0 = n;
        let mut at = folder;
        while let Some((up, _)) = at.rsplit_once('\\') {
            let up = up.to_owned();
            if !roots.iter().any(|r| up.starts_with(r.as_str())) {
                break;
            }
            own.entry(up.clone()).or_default();
            at = up;
        }
    }
    let all: Vec<String> = own.keys().cloned().collect();
    for folder in &all {
        if let Some((up, _)) = folder.rsplit_once('\\') {
            if let Some(o) = own.get_mut(up) {
                o.1 += 1
            }
        }
    }
    // A shelf only holds other things: the folders people are given, and below them what has many folders and hardly a file.
    let shelf = |f: &str| roots.iter().any(|r| r == f) || own.get(f).is_some_and(|o| o.1 >= 3 && o.0 <= o.1 / 2) && !Path::new(f).join(".git").exists();
    let home = |folder: &str| -> Option<String> {
        let root = roots.iter().filter(|r| folder.starts_with(r.as_str())).max_by_key(|r| r.len())?;
        let mut at = root.clone();
        for part in folder[root.len()..].split('\\').filter(|p| !p.is_empty()) {
            if !shelf(&at) {
                break;
            }
            at = format!("{}{part}", store::below(&at));
        }
        (at != *root).then_some(at)
    };
    struct Found {
        edits: usize,
        days: HashSet<i64>,
        last: i64,
        kinds: HashMap<String, usize>,
        recent: Vec<String>,
    }
    let mut found: HashMap<String, Found> = HashMap::new();
    let mut q = db.prepare("SELECT i.folder,i.name,i.kind,t.at FROM touched t JOIN items i ON i.id=t.id WHERE t.at>=? ORDER BY t.at DESC LIMIT 40000")?;
    for r in q.query_map([since], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?, r.get::<_, i64>(3)?)))? {
        let (folder, name, kind, at) = r?;
        let Some(place) = home(&folder) else { continue };
        let f = found.entry(place).or_insert(Found { edits: 0, days: HashSet::new(), last: 0, kinds: HashMap::new(), recent: vec![] });
        f.edits += 1;
        f.days.insert(at / 86400);
        f.last = f.last.max(at);
        *f.kinds.entry(kind).or_default() += 1;
        if f.recent.len() < 8 && !f.recent.contains(&name) {
            f.recent.push(name)
        }
    }
    let mut out: Vec<_> = found.into_iter().filter(|(_, f)| f.edits >= 3).collect();
    out.sort_by_key(|(_, f)| std::cmp::Reverse((f.days.len().min(4), f.last)));
    let mut list = vec![];
    for (folder, f) in out.into_iter().take(40) {
        let about: String = db
            .prepare_cached("SELECT substr(body,1,500) FROM items WHERE source='file' AND folder=? AND body<>'' ORDER BY (lower(name) LIKE 'readme%') DESC,at DESC LIMIT 1")?
            .query_row([&folder], |r| r.get(0))
            .unwrap_or_default();
        let files: usize = db.prepare_cached("SELECT count(*) FROM items WHERE source='file' AND (folder=?1 OR substr(folder,1,length(?1)+1)=?1||'\\') AND kind<>'folder'")?.query_row([&folder], |r| r.get(0))?;
        list.push(serde_json::json!({"folder":folder,"files":files,"edits":f.edits,"days":f.days.len(),"last":f.last,"kinds":f.kinds,"recent":f.recent,"about":about}));
    }
    Ok(list)
}

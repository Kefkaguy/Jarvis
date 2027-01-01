//! What takes up the room on a disk, and which files are there twice. Both only look. Nothing is ever changed here.
use crate::crawl::{IN_THE_CLOUD, marks};
use anyhow::Result;
use serde_json::{Value as V, json};
use std::{
    collections::HashMap,
    fs::{self, File},
    io::{Read, Seek, SeekFrom},
    path::{Path, PathBuf},
    sync::{Condvar, Mutex},
    time::{Instant, UNIX_EPOCH},
};

/// Folders that programs can make again at any time.
fn remade(name: &str, path: &Path) -> Option<&'static str> {
    match name {
        "node_modules" => Some("packages"),
        "__pycache__" | ".pytest_cache" | ".gradle" | ".next" | ".parcel-cache" => Some("cache"),
        "target" if path.join("CACHEDIR.TAG").exists() || path.parent().is_some_and(|p| p.join("Cargo.toml").exists()) => Some("build"),
        _ if path.join("pyvenv.cfg").exists() => Some("packages"),
        _ => None,
    }
}
#[derive(Default)]
struct Sums {
    folders: HashMap<PathBuf, (u64, u64)>,
    kinds: HashMap<&'static str, u64>,
    files: Vec<(u64, i64, PathBuf)>,
    remade: HashMap<PathBuf, (&'static str, u64, i64)>,
    closed: u64,
}
fn at(m: &fs::Metadata) -> i64 {
    m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs() as i64)
}
pub fn space(root: &Path) -> Result<()> {
    let root = PathBuf::from(crate::store::below(&root.to_string_lossy()));
    let deep = root.components().count();
    let todo = Mutex::new((vec![(root.clone(), None::<PathBuf>)], 0usize)); // what is left, and how many are at work
    let (wake, all) = (Condvar::new(), Mutex::new(Sums::default()));
    std::thread::scope(|s| {
        for _ in 0..4 {
            s.spawn(|| {
                let mut sums = Sums::default();
                loop {
                    let (folder, within) = {
                        let mut q = todo.lock().unwrap();
                        loop {
                            if let Some(next) = q.0.pop() {
                                q.1 += 1;
                                break next;
                            }
                            if q.1 == 0 {
                                wake.notify_all();
                                let mut a = all.lock().unwrap();
                                sums.folders.drain().for_each(|(k, v)| { let e = a.folders.entry(k).or_default(); e.0 += v.0; e.1 += v.1 });
                                sums.kinds.drain().for_each(|(k, v)| *a.kinds.entry(k).or_default() += v);
                                sums.remade.drain().for_each(|(k, v)| { let e = a.remade.entry(k).or_insert((v.0, 0, 0)); e.1 += v.1; e.2 = e.2.max(v.2) });
                                a.files.append(&mut sums.files);
                                a.closed += sums.closed;
                                return;
                            }
                            q = wake.wait(q).unwrap();
                        }
                    };
                    let (mut more, mut size, mut count) = (vec![], 0, 0);
                    match fs::read_dir(&folder) {
                        Ok(list) => {
                            for e in list.flatten() {
                                let Ok(m) = e.metadata() else { continue };
                                // Links point to something that is counted where it lies.
                                if m.file_type().is_symlink() || marks(&m) & 0x400 != 0 && m.is_dir() && marks(&m) & IN_THE_CLOUD == 0 {
                                    continue;
                                }
                                let path = e.path();
                                if m.is_dir() {
                                    let mine = within.clone().or_else(|| remade(&e.file_name().to_string_lossy().to_lowercase(), &path).map(|what| { sums.remade.entry(path.clone()).or_insert((what, 0, 0)); path.clone() }));
                                    more.push((path, mine));
                                    continue;
                                }
                                let here = if marks(&m) & IN_THE_CLOUD != 0 { 0 } else { m.len() };
                                size += here;
                                count += 1;
                                *sums.kinds.entry(crate::store::kind_of(&e.file_name().to_string_lossy()).0).or_default() += here;
                                if let Some(w) = &within {
                                    let r = sums.remade.entry(w.clone()).or_insert(("cache", 0, 0));
                                    (r.1, r.2) = (r.1 + here, r.2.max(at(&m)));
                                }
                                if here > 50 << 20 {
                                    sums.files.push((here, at(&m), path));
                                }
                            }
                        }
                        Err(_) => sums.closed += 1,
                    }
                    for up in folder.ancestors().take_while(|a| a.starts_with(&root)).filter(|a| a.components().count() <= deep + 4) {
                        let f = sums.folders.entry(up.to_owned()).or_default();
                        (f.0, f.1) = (f.0 + size, f.1 + count);
                    }
                    let mut q = todo.lock().unwrap();
                    q.0.extend(more);
                    q.1 -= 1;
                    wake.notify_all();
                }
            });
        }
    });
    let mut a = all.into_inner().unwrap();
    let whole = a.folders.get(&root).copied().unwrap_or_default();
    let mut folders: Vec<_> = a.folders.into_iter().filter(|(p, f)| *p != root && f.0 > 100 << 20).collect();
    folders.sort_by_key(|f| std::cmp::Reverse(f.1.0));
    a.files.sort_by_key(|f| std::cmp::Reverse(f.0));
    let mut made: Vec<_> = a.remade.into_iter().filter(|r| r.1.1 > 50 << 20).collect();
    made.sort_by_key(|r| std::cmp::Reverse(r.1.1));
    println!("{}", json!({
        "root":root.to_string_lossy(),"size":whole.0,"files":whole.1,"closed":a.closed,"kinds":a.kinds,
        "folders":folders.iter().take(160).map(|(p, f)| json!({"path":p.to_string_lossy(),"size":f.0,"files":f.1,"level":p.components().count() - deep})).collect::<Vec<V>>(),
        "largest":a.files.iter().take(60).map(|f| json!({"path":f.2.to_string_lossy(),"size":f.0,"at":f.1})).collect::<Vec<V>>(),
        "remade":made.iter().take(40).map(|(p, r)| json!({"path":p.to_string_lossy(),"what":r.0,"size":r.1,"at":r.2})).collect::<Vec<V>>(),
    }));
    Ok(())
}

/// The beginning and the end of a file as one number. It only sorts out what cannot be the same.
fn mark(path: &Path, size: u64) -> Option<u64> {
    let (mut f, mut raw) = (File::open(path).ok()?, vec![]);
    f.by_ref().take(32 << 10).read_to_end(&mut raw).ok()?;
    if size > 64 << 10 {
        f.seek(SeekFrom::End(-(32 << 10))).ok()?;
        f.take(32 << 10).read_to_end(&mut raw).ok()?;
    }
    Some(raw.iter().fold(0xcbf29ce484222325, |h, b| (h ^ *b as u64).wrapping_mul(0x100000001b3)))
}
/// Letter by letter. Somebody may delete one of them because of this answer, so nothing less is enough.
fn equal(a: &Path, b: &Path) -> bool {
    let (Ok(mut a), Ok(mut b)) = (File::open(a), File::open(b)) else { return false };
    let (mut x, mut y) = (vec![0; 1 << 20], vec![0; 1 << 20]);
    loop {
        let Ok(n) = a.read(&mut x) else { return false };
        if n == 0 {
            return matches!(b.read(&mut y), Ok(0));
        }
        if b.read_exact(&mut y[..n]).is_err() || x[..n] != y[..n] {
            return false;
        }
    }
}
pub fn twins(db: &Path) -> Result<()> {
    let db = rusqlite::Connection::open_with_flags(db, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY)?;
    let began = Instant::now();
    let mut q = db.prepare("SELECT id,key,size,at FROM items WHERE source='file' AND kind NOT IN ('folder','code') AND size>=65536 AND size IN (SELECT size FROM items WHERE source='file' AND size>=65536 GROUP BY size HAVING count(*)>1) ORDER BY size DESC")?;
    let all: Vec<(i64, PathBuf, u64, i64)> = q.query_map([], |r| Ok((r.get(0)?, PathBuf::from(r.get::<_, String>(1)?), r.get::<_, i64>(2)? as u64, r.get(3)?)))?.collect::<rusqlite::Result<_>>()?;
    let (mut groups, mut whole) = (vec![], true);
    for same in all.chunk_by(|a, b| a.2 == b.2) {
        if began.elapsed().as_secs() > 90 {
            whole = false;
            break;
        }
        let mut marked: HashMap<u64, Vec<&(i64, PathBuf, u64, i64)>> = HashMap::new();
        for f in same.iter().filter(|f| fs::metadata(&f.1).is_ok_and(|m| m.len() == f.2 && marks(&m) & IN_THE_CLOUD == 0)) {
            if let Some(m) = mark(&f.1, f.2) {
                marked.entry(m).or_default().push(f)
            }
        }
        for mut some in marked.into_values().filter(|s| s.len() > 1) {
            while some.len() > 1 {
                let first = some.remove(0);
                let (mut twins, mut rest) = (vec![first], vec![]);
                for f in some { if equal(&first.1, &f.1) { twins.push(f) } else { rest.push(f) } }
                some = rest;
                if twins.len() > 1 {
                    // The oldest is the one the others were made from.
                    twins.sort_by_key(|f| (f.3, f.1.as_os_str().len()));
                    groups.push(json!({"size":first.2,"files":twins.iter().map(|f| json!({"id":f.0,"path":f.1.to_string_lossy(),"at":f.3})).collect::<Vec<V>>()}))
                }
            }
        }
    }
    groups.sort_by_key(|g| std::cmp::Reverse(g["size"].as_u64().unwrap_or(0) * (g["files"].as_array().map_or(1, Vec::len) as u64 - 1)));
    let spare: u64 = groups.iter().map(|g| g["size"].as_u64().unwrap_or(0) * (g["files"].as_array().map_or(1, Vec::len) as u64 - 1)).sum();
    groups.truncate(300);
    println!("{}", json!({"groups":groups,"spare":spare,"whole":whole}));
    Ok(())
}

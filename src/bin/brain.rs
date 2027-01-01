//! Musicle local assistant. One JSON line per request, no network or microphone.
use anyhow::{Result, bail};
use chrono::{Duration, Local};
use rusqlite::{Connection, params};
use serde_json::{Value as V, json};
use std::{
    io::{self, BufRead, Write},
    time::Instant,
};

#[cfg(windows)]
/// The program in front, and the title of its window if that is allowed. The title is only compared with names of files and never stored.
fn foreground(titles: bool) -> Option<(String, String)> {
    #[repr(C)]
    struct Input {
        size: u32,
        time: u32,
    }
    #[link(name = "user32")]
    unsafe extern "system" {
        fn GetForegroundWindow() -> isize;
        fn GetWindowThreadProcessId(w: isize, id: *mut u32) -> u32;
        fn GetWindowTextW(w: isize, p: *mut u16, len: i32) -> i32;
        fn GetLastInputInfo(p: *mut Input) -> i32;
    }
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetTickCount() -> u32;
        fn OpenProcess(flags: u32, inherit: i32, id: u32) -> isize;
        fn QueryFullProcessImageNameW(h: isize, flags: u32, p: *mut u16, n: *mut u32) -> i32;
        fn CloseHandle(h: isize) -> i32;
    }
    // Only the active window. Never its contents and never what is typed.
    unsafe {
        let mut i = Input {
            size: std::mem::size_of::<Input>() as u32,
            time: 0,
        };
        if GetLastInputInfo(&mut i) == 0 || GetTickCount().wrapping_sub(i.time) > 180000 {
            return None;
        }
        let w = GetForegroundWindow();
        let mut id = 0;
        if w == 0 || GetWindowThreadProcessId(w, &mut id) == 0 {
            return None;
        }
        let h = OpenProcess(0x1000, 0, id);
        if h == 0 {
            return None;
        }
        let mut buf = [0u16; 1024];
        let mut n = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(h, 0, buf.as_mut_ptr(), &mut n);
        CloseHandle(h);
        if ok == 0 {
            return None;
        }
        let path = String::from_utf16_lossy(&buf[..n as usize]);
        let app = std::path::Path::new(&path)
            .file_stem()?
            .to_str()?
            .to_lowercase();
        if matches!(
            app.as_str(),
            "pythonw" | "musicle" | "lockapp" | "logonui" | "screensaver" | "searchhost"
        ) {
            return None;
        }
        let n = if titles { GetWindowTextW(w, buf.as_mut_ptr(), buf.len() as i32).max(0) } else { 0 };
        Some((app, String::from_utf16_lossy(&buf[..n as usize])))
    }
}
#[cfg(not(windows))]
fn foreground(_: bool) -> Option<(String, String)> {
    None
}

/// What can be known about somebody: something they said, something picked up, a taste, a decision, something unfinished, an aim, how he shall be.
const KINDS: [&str; 7] = ["note", "learned", "like", "decision", "open", "goal", "manner"];

#[derive(Default)]
struct State {
    last: Option<Instant>,
    work: u64,
    away: u64,
    app: String,
    spoken: String,
    until: i64,
    family: bool,
    recent: String,
    recent_time: i64,
}
fn text<'a>(v: &'a V, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("").trim()
}
fn yes(v: &V, k: &str) -> bool {
    v[k] == true
}
fn date(days: i64) -> String {
    (Local::now().date_naive() - Duration::days(days.clamp(0, 365))).to_string()
}
fn now() -> i64 {
    Local::now().timestamp()
}
/// "code · Project" becomes "Visual Studio Code · Project" once the app's name is known.
fn label(db: &Connection, app: &str) -> String {
    let (exe, project) = app
        .split_once(" · ")
        .map_or((app, None), |(a, b)| (a, Some(b)));
    let name: String = db
        .query_row("SELECT name FROM apps WHERE exe=?", [exe], |r| r.get(0))
        .unwrap_or_else(|_| exe.to_owned());
    match project {
        Some(p) => format!("{name} · {p}"),
        None => name,
    }
}
/// Older rows used the focused program as the activity. Those are not activities.
const ACTIVITY: &str = "CASE WHEN context IN (SELECT exe FROM apps) OR context IN (SELECT app FROM focus) THEN '' ELSE context END";
fn summary(db: &Connection, days: i64) -> Result<String> {
    let d = date(days);
    let mut lines = vec![];
    let mut q = db.prepare(
        "SELECT app,sum(seconds) FROM focus WHERE day=? GROUP BY app ORDER BY 2 DESC LIMIT 10",
    )?;
    for row in q.query_map([&d], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))? {
        let (app, s) = row?;
        lines.push(format!(
            "used {} ≈ {} min",
            label(db, &app),
            ((s + 30) / 60).max(1)
        ));
    }
    let mut q = db.prepare(
        "SELECT body FROM journal WHERE kind='session' AND date(at,'unixepoch','localtime')=? ORDER BY id",
    )?;
    for row in q.query_map([&d], |r| r.get::<_, String>(0))? {
        lines.push(format!("said they were on: {}", row?));
    }
    // What he saw on the screen, noted every few hours.
    let mut q = db.prepare(
        "SELECT strftime('%H:%M',at,'unixepoch','localtime'),body FROM journal WHERE kind='seen' AND date(at,'unixepoch','localtime')=? ORDER BY id DESC LIMIT 14",
    )?;
    for row in q.query_map([&d], |r| {
        Ok(format!("around {} {}", r.get::<_, String>(0)?, r.get::<_, String>(1)?))
    })? {
        lines.push(row?);
    }
    let mut q=db.prepare("SELECT DISTINCT artist,title FROM listens WHERE day=? AND kind IN ('listen','like','remember') ORDER BY at DESC LIMIT 6")?;
    for row in q.query_map([&d], |r| {
        Ok(format!(
            "listened to {} — {}",
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?
        ))
    })? {
        lines.push(row?);
    }
    if lines.is_empty() {
        return Ok(format!("{d} · No activity recorded."));
    }
    Ok(format!("{d} · {}", lines.join("  /  ")))
}
/// The days from `days` ago back over `span` days, leaving out the empty ones.
fn period(db: &Connection, days: i64, span: i64) -> Result<String> {
    let mut found = vec![];
    for back in days..days + span.clamp(1, 31) {
        let day = summary(db, back)?;
        if !day.ends_with("No activity recorded.") {
            found.push(day);
        }
    }
    if found.is_empty() {
        return summary(db, days);
    }
    Ok(found.join("\n"))
}
fn picks(db: &Connection, context: &str, family: bool) -> Result<Vec<V>> {
    let mut q = db.prepare(
        "SELECT id,artist,title,
      sum(CASE kind WHEN 'listen' THEN 1 WHEN 'remember' THEN 6 WHEN 'like' THEN 4 ELSE 0 END) score
      FROM listens WHERE context=?1 AND context<>'' AND (?2=0 OR id IN (SELECT id FROM approved))
      AND id NOT IN (SELECT id FROM listens WHERE kind='dislike')
      GROUP BY id HAVING score>=2 ORDER BY score DESC,max(at) DESC LIMIT 5",
    )?;
    let rows=q.query_map(params![context,family],|r|Ok(json!({"id":r.get::<_,String>(0)?,"artist":r.get::<_,String>(1)?,"title":r.get::<_,String>(2)?,"source":"Memory"})))?;
    Ok(rows.collect::<rusqlite::Result<_>>()?)
}
impl State {
    fn context(&self) -> String {
        if self.until > now() {
            return self.spoken.clone();
        }
        if now() - self.recent_time < 180 {
            return self.recent.clone();
        }
        String::new()
    }
    fn request(&mut self, db: &Connection, v: &V) -> Result<V> {
        let t = &v["track"];
        let id = text(t, "id");
        let op = text(v, "op");
        match op {
            "reset" => {
                self.spoken.clear();
                self.until = 0;
                self.family = false;
            }
            "clear" => {
                unsafe_copy(db);
                db.execute_batch(
                    "BEGIN;DELETE FROM listens;DELETE FROM focus;DELETE FROM approved;DELETE FROM tastes;DELETE FROM journal;DELETE FROM profile;DELETE FROM app_activity;DELETE FROM apps;DELETE FROM projects;DELETE FROM spans;COMMIT;",
                )?;
                *self = Self::default();
            }
            "profile" => {
                let tx = db.unchecked_transaction()?;
                let name = text(v, "name");
                if !name.is_empty() {
                    tx.execute("DELETE FROM journal WHERE kind='name'", [])?;
                    tx.execute(
                        "INSERT INTO journal(kind,body,at) VALUES('name',?,?)",
                        params![name, now()],
                    )?;
                }
                tx.execute(
                    "INSERT OR REPLACE INTO profile VALUES(1,?)",
                    [text(v, "interests")],
                )?;
                tx.execute("DELETE FROM app_activity", [])?;
                if let Some(map) = v["apps"].as_object() {
                    for (exe, label) in map.iter().take(50) {
                        if let Some(activity) = label.as_str() {
                            tx.execute(
                                "INSERT OR REPLACE INTO app_activity VALUES(?,?)",
                                params![exe.to_lowercase(), activity.to_lowercase()],
                            )?;
                        }
                    }
                }
                tx.commit()?;
                self.recent.clear();
            }
            "settings" => {
                self.app.clear();
                self.recent.clear();
                self.work = 0;
                self.last = None;
            }
            "tick" => {
                let ts = Instant::now();
                let dt = self
                    .last
                    .replace(ts)
                    .map_or(0, |a| ts.duration_since(a).as_secs());
                let active = if yes(v, "tracking") || yes(v, "reminders") {
                    foreground(yes(v, "projects") && yes(v, "tracking"))
                } else {
                    None
                };
                if dt > 45 {
                    self.work = 0;
                    self.recent.clear();
                }
                if active.is_some() {
                    self.away = 0;
                    if dt <= 45 {
                        self.work += dt
                    }
                } else {
                    self.away += dt;
                    if self.away >= 180 {
                        self.work = 0
                    }
                }
                let (app, title) = active.unwrap_or_default();
                self.app = if yes(v, "tracking") { app } else { String::new() };
                if !self.app.is_empty() {
                    let exe = self.app.split(" · ").next().unwrap_or_default();
                    self.recent = db
                        .query_row(
                            "SELECT activity FROM app_activity WHERE exe=?1 OR exe=(SELECT lower(name) FROM apps WHERE exe=?1)",
                            [exe],
                            |r| r.get(0),
                        )
                        .unwrap_or_default();
                    self.recent_time = now();
                    if dt > 0 && dt <= 45 {
                        db.execute("INSERT INTO focus VALUES(?,?,?) ON CONFLICT(day,app) DO UPDATE SET seconds=seconds+excluded.seconds",params![date(0),self.app,dt])?;
                    }
                }
                let remind = yes(v, "reminders")
                    && self.away == 0
                    && self.work >= 60 * v["minutes"].as_u64().unwrap_or(60).clamp(5, 240);
                if remind {
                    self.work = 0
                }
                return Ok(json!({"remind":remind,"context":self.context(),"app":self.app,"title":title,"away":self.away}));
            }
            "summary" => return Ok(json!({"today":summary(db,0)?,"yesterday":summary(db,1)?})),
            "family" => {
                return Ok(
                    json!({"on":self.family,"ids":db.prepare("SELECT id FROM approved")?.query_map([],|r|r.get::<_,String>(0))?.collect::<rusqlite::Result<Vec<_>>>()?}),
                );
            }
            "approve" if !id.is_empty() => {
                db.execute(
                    if yes(v, "value") {
                        "INSERT OR IGNORE INTO approved VALUES(?)"
                    } else {
                        "DELETE FROM approved WHERE id=?"
                    },
                    [id],
                )?;
            }
            "log" if !id.is_empty() && yes(v, "learn") => {
                let kind = text(v, "kind");
                let ctx = if v["context"].is_string() {
                    text(v, "context").to_owned()
                } else {
                    self.context()
                };
                if matches!(kind, "like" | "dislike" | "neutral" | "remember") {
                    db.execute(
                        "DELETE FROM listens WHERE id=? AND kind IN ('like','dislike','neutral')",
                        [id],
                    )?;
                }
                if matches!(kind, "listen" | "like" | "dislike" | "remember") {
                    db.execute(
                        "INSERT INTO listens VALUES(?,?,?,?,?,?,?)",
                        params![
                            date(0),
                            now(),
                            ctx,
                            id,
                            text(t, "artist"),
                            text(t, "title"),
                            kind
                        ],
                    )?;
                }
            }
            "save" => {
                let kind = text(v, "kind");
                let body = text(v, "body");
                if !(KINDS.contains(&kind) || matches!(kind, "name" | "chat" | "alarm" | "seen" | "day"))
                    || body.is_empty()
                    || body.len() > 8192
                {
                    bail!("Invalid entry")
                }
                if kind == "name" {
                    db.execute("DELETE FROM journal WHERE kind='name'", [])?;
                }
                let due = if kind == "alarm" {
                    now() + 60 * v["minutes"].as_i64().unwrap_or(1).clamp(1, 525600)
                } else {
                    now()
                };
                let at = v["at"].as_i64().filter(|_| kind == "day").unwrap_or(due);
                if kind == "day" {
                    db.execute("DELETE FROM journal WHERE kind='day' AND date(at,'unixepoch','localtime')=date(?,'unixepoch','localtime')", [at])?;
                }
                db.execute(
                    "INSERT INTO journal(kind,body,at,source,sure,until,project,proof,chat,last) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    params![
                        kind, body, at, text(v, "source"), v["sure"].as_f64().unwrap_or(1.).clamp(0.05, 1.), v["until"].as_i64().unwrap_or(0),
                        v["project"].as_i64().unwrap_or(0), text(v, "proof"), text(v, "chat"), now()
                    ],
                )?;
                return Ok(json!({"id":db.last_insert_rowid()}));
            }
            // --- what he knows, with where it comes from and how sure it is
            "memories" => {
                // Time decides too: what was only meant for a while is over when the while is over.
                db.execute("UPDATE journal SET state='over' WHERE state='' AND kind<>'open' AND until>0 AND until<?", [now()])?;
                let all = yes(v, "all");
                let mut q = db.prepare(
                    "SELECT id,kind,body,at,source,sure,until,project,proof,chat,heard,state,next,last FROM journal WHERE kind IN ('note','learned','like','decision','open','goal','manner')
                     AND (?1 OR state='' OR state IN ('paused','waiting')) AND (?2=0 OR project=?2) ORDER BY id DESC LIMIT 3000",
                )?;
                let rows = q
                    .query_map(params![all, v["project"].as_i64().unwrap_or(0)], |r| {
                        Ok(json!({"id":r.get::<_, i64>(0)?,"kind":r.get::<_, String>(1)?,"body":r.get::<_, String>(2)?,"at":r.get::<_, i64>(3)?,"source":r.get::<_, String>(4)?,
                            "sure":r.get::<_, f64>(5)?,"until":r.get::<_, i64>(6)?,"project":r.get::<_, i64>(7)?,"proof":r.get::<_, String>(8)?,"chat":r.get::<_, String>(9)?,
                            "heard":r.get::<_, i64>(10)?,"state":r.get::<_, String>(11)?,"next":r.get::<_, i64>(12)?,"last":r.get::<_, i64>(13)?}))
                    })?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                return Ok(json!({"memories":rows}));
            }
            "mend" => {
                let id = v["id"].as_i64().unwrap_or(0);
                match text(v, "how") {
                    // Heard again: a little surer each time, never quite sure.
                    "again" => db.execute("UPDATE journal SET heard=heard+1,last=?2,state=CASE WHEN state IN ('paused','waiting') THEN '' ELSE state END,sure=max(sure,min(.97,1-(1-sure)*.55)),until=CASE WHEN until>0 THEN max(until,?3) ELSE 0 END WHERE id=?1", params![id, now(), v["until"].as_i64().unwrap_or(0)])?,
                    "right" => db.execute("UPDATE journal SET sure=1,source='told',until=0,state='',last=?2 WHERE id=?1", params![id, now()])?,
                    "doubt" => db.execute("UPDATE journal SET sure=max(.05,sure*.6),state='doubt',next=?2 WHERE id=?1", params![id, v["next"].as_i64().unwrap_or(0)])?,
                    "replaced" => db.execute("UPDATE journal SET state='old',next=?2,last=?3 WHERE id=?1", params![id, v["next"].as_i64().unwrap_or(0), now()])?,
                    // What becomes of a task. Resting is not the same as given up: only the owner gives something up.
                    how @ ("done" | "paused" | "waiting" | "dropped" | "archived") => db.execute(
                        "UPDATE journal SET state=?2,last=CASE WHEN ?4 THEN last ELSE ?3 END,proof=CASE WHEN ?5='' THEN proof ELSE ?5 END WHERE id=?1 AND (kind='open' OR ?2='archived')",
                        params![id, how, now(), yes(v, "quietly"), text(v, "proof")],
                    )?,
                    "weaker" => db.execute("UPDATE journal SET sure=?2 WHERE id=?1", params![id, v["sure"].as_f64().unwrap_or(0.5).clamp(0.05, 1.)])?,
                    "over" => db.execute("UPDATE journal SET state='over',last=?2 WHERE id=?1", params![id, now()])?,
                    "back" => db.execute("UPDATE journal SET state='',next=0,until=0,last=?2 WHERE id=?1", params![id, now()])?,
                    "project" => db.execute("UPDATE journal SET project=?2 WHERE id=?1", params![id, v["project"].as_i64().unwrap_or(0)])?,
                    "kind" if KINDS.contains(&text(v, "kind")) => db.execute("UPDATE journal SET kind=?2 WHERE id=?1", params![id, text(v, "kind")])?,
                    _ => bail!("Unknown change"),
                };
            }
            "days" => {
                let mut q = db.prepare("SELECT id,body,date(at,'unixepoch','localtime'),at FROM journal WHERE kind='day' ORDER BY at DESC LIMIT ?")?;
                let rows = q
                    .query_map([v["most"].as_i64().unwrap_or(30)], |r| Ok(json!({"id":r.get::<_, i64>(0)?,"body":r.get::<_, String>(1)?,"day":r.get::<_, String>(2)?,"at":r.get::<_, i64>(3)?})))?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                return Ok(json!({"days":rows}));
            }
            // --- projects: found on the disk or named in talk
            "project" => {
                let id = v["id"].as_i64().unwrap_or(0);
                if text(v, "how") == "forget" {
                    db.execute("DELETE FROM projects WHERE id=?", [id])?;
                    db.execute("UPDATE journal SET project=0 WHERE project=?", [id])?;
                    db.execute("UPDATE spans SET project=0 WHERE project=?", [id])?;
                    return Ok(json!({}));
                }
                if id > 0 {
                    for field in ["name", "folder", "about", "state", "source"] {
                        if let Some(value) = v[field].as_str() {
                            db.execute(&format!("UPDATE projects SET {field}=? WHERE id=?"), params![value.trim(), id])?;
                        }
                    }
                    if let Some(last) = v["last"].as_i64() {
                        db.execute("UPDATE projects SET last=max(last,?) WHERE id=?", [last, id])?;
                    }
                    return Ok(json!({"id":id}));
                }
                if text(v, "name").is_empty() {
                    bail!("A project needs a name")
                }
                db.execute(
                    "INSERT INTO projects(name,folder,about,state,source,first,last) VALUES(?,?,?,?,?,?,?)",
                    params![text(v, "name"), text(v, "folder"), text(v, "about"), text(v, "state"), text(v, "source"), now(), v["last"].as_i64().unwrap_or_else(now)],
                )?;
                return Ok(json!({"id":db.last_insert_rowid()}));
            }
            "projects" => {
                let mut q = db.prepare(
                    "SELECT id,name,folder,about,state,source,first,last,(SELECT ifnull(sum(till-since),0) FROM spans WHERE project=p.id),
                     (SELECT ifnull(sum(till-since),0) FROM spans WHERE project=p.id AND since>?1) FROM projects p ORDER BY last DESC",
                )?;
                let rows = q
                    .query_map([now() - 7 * 86400], |r| {
                        Ok(json!({"id":r.get::<_, i64>(0)?,"name":r.get::<_, String>(1)?,"folder":r.get::<_, String>(2)?,"about":r.get::<_, String>(3)?,"state":r.get::<_, String>(4)?,
                            "source":r.get::<_, String>(5)?,"first":r.get::<_, i64>(6)?,"last":r.get::<_, i64>(7)?,"seconds":r.get::<_, i64>(8)?,"week":r.get::<_, i64>(9)?}))
                    })?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                return Ok(json!({"projects":rows}));
            }
            // --- what was worked on and when. One line for as long as it stays the same
            "span" => {
                let (project, app, at) = (v["project"].as_i64().unwrap_or(0), text(v, "app"), v["at"].as_i64().unwrap_or_else(now));
                let last: Option<(i64, i64, String, i64)> = db.query_row("SELECT id,project,app,till FROM spans ORDER BY id DESC LIMIT 1", [], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?))).ok();
                match last {
                    Some((id, p, a, till)) if p == project && a == app && at - till <= 90 => db.execute("UPDATE spans SET till=? WHERE id=?", [at, id])?,
                    _ => db.execute("INSERT INTO spans(since,till,project,app) VALUES(?,?,?,?)", params![last.filter(|l| at - l.3 <= 45).map_or(at - 15, |l| l.3), at, project, app])?,
                };
                db.execute("DELETE FROM spans WHERE till<?", [now() - 120 * 86400])?;
                if project > 0 {
                    db.execute("UPDATE projects SET last=max(last,?) WHERE id=?", [at, project])?;
                }
            }
            "spans" => {
                let mut q = db.prepare("SELECT since,till,project,app FROM spans WHERE till>=? AND since<? ORDER BY id")?;
                let rows = q
                    .query_map([v["since"].as_i64().unwrap_or(0), v["until"].as_i64().unwrap_or(i64::MAX)], |r| {
                        Ok((r.get::<_, i64>(0)?, r.get::<_, i64>(1)?, r.get::<_, i64>(2)?, r.get::<_, String>(3)?))
                    })?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                let rows: Vec<V> = rows.into_iter().map(|(a, b, p, app)| json!({"since":a,"till":b,"project":p,"app":label(db, &app)})).collect();
                return Ok(json!({"spans":rows}));
            }
            "names" => {
                if let Some(map) = v["names"].as_object() {
                    let tx = db.unchecked_transaction()?;
                    for (exe, name) in map.iter().take(600) {
                        if let Some(name) = name.as_str() {
                            tx.execute(
                                "INSERT OR REPLACE INTO apps VALUES(?,?)",
                                params![exe.to_lowercase(), name],
                            )?;
                        }
                    }
                    tx.commit()?;
                }
            }
            "assign" => {
                let exe = text(v, "exe").to_lowercase();
                let activity: String = text(v, "activity")
                    .to_lowercase()
                    .chars()
                    .take(60)
                    .collect();
                if exe.is_empty() {
                    bail!("Which app?")
                }
                if activity.is_empty() {
                    db.execute("DELETE FROM app_activity WHERE exe=?", [exe])?;
                } else {
                    db.execute(
                        "INSERT OR REPLACE INTO app_activity VALUES(?,?)",
                        params![exe, activity],
                    )?;
                }
                self.recent.clear();
            }
            "forget_song" => {
                db.execute("DELETE FROM listens WHERE id=?", [text(v, "song")])?;
            }
            "forget_app" => {
                db.execute(
                    "DELETE FROM focus WHERE day=? AND app=?",
                    [text(v, "day"), text(v, "app")],
                )?;
            }
            "wipe" => {
                unsafe_copy(db);
                db.execute_batch(match text(v, "what") {
                    "activity" => "DELETE FROM focus;DELETE FROM spans;DELETE FROM journal WHERE kind IN ('session','seen','day');",
                    "projects" => "DELETE FROM projects;DELETE FROM spans;UPDATE journal SET project=0;",
                    "music" => "DELETE FROM listens;DELETE FROM tastes;",
                    "notes" => "DELETE FROM journal WHERE kind IN ('note','learned','alarm','done','like','decision','open','goal','manner');",
                    "chat" => "DELETE FROM journal WHERE kind='chat';",
                    "apps" => "DELETE FROM app_activity;",
                    _ => bail!("Unknown memory section"),
                })?;
                self.spoken.clear();
                self.until = 0;
                self.recent.clear();
            }
            // A whole second copy, made anew once a day, for the case that the first one is damaged one day.
            "safe" => {
                let copy = safe(db);
                let _ = std::fs::remove_file(&copy);
                db.execute("VACUUM INTO ?", [copy.to_string_lossy()])?;
                return Ok(json!({"size":std::fs::metadata(&copy)?.len()}));
            }
            "forget" => {
                unsafe_copy(db);
                db.execute(
                    "DELETE FROM journal WHERE id=?",
                    [v["id"].as_i64().unwrap_or(0)],
                )?;
            }
            "due" => {
                let due:Option<(i64,String)>=db.query_row("SELECT id,body FROM journal WHERE kind='alarm' AND at<=? ORDER BY at LIMIT 1",[now()],|r|Ok((r.get(0)?,r.get(1)?))).ok();
                if let Some((id, body)) = due {
                    db.execute("UPDATE journal SET kind='done' WHERE id=?", [id])?;
                    return Ok(json!({"reminder":body}));
                }
            }
            "library" => {
                let mut q=db.prepare("SELECT id,kind,body,datetime(at,'unixepoch','localtime') FROM journal WHERE (kind!='chat' AND kind NOT IN ('day','like','decision','open','goal','manner') AND state='') OR id IN (SELECT id FROM journal WHERE kind='chat' ORDER BY id DESC LIMIT 50) ORDER BY id DESC LIMIT 200")?;
                let records=q.query_map([],|r|Ok(json!({"id":r.get::<_,i64>(0)?,"kind":r.get::<_,String>(1)?,"body":r.get::<_,String>(2)?,"date":r.get::<_,String>(3)?})))?.collect::<rusqlite::Result<Vec<_>>>()?;
                let mut q = db.prepare(&format!(
                    "SELECT {ACTIVITY},artist||' — '||title,id,max(at) FROM listens WHERE kind!='dislike' GROUP BY id
                     UNION ALL SELECT context,topic,'',at FROM tastes ORDER BY 4 DESC LIMIT 120"
                ))?;
                let music = q
                    .query_map([], |r| {
                        Ok([
                            r.get::<_, String>(0)?,
                            r.get::<_, String>(1)?,
                            r.get::<_, String>(2)?,
                        ])
                    })?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                let mut q = db.prepare(
                    "SELECT day,app,seconds FROM focus WHERE day>=? ORDER BY day DESC,seconds DESC LIMIT 200",
                )?;
                let used = q
                    .query_map([date(13)], |r| {
                        Ok((
                            r.get::<_, String>(0)?,
                            r.get::<_, String>(1)?,
                            r.get::<_, i64>(2)?,
                        ))
                    })?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                let used: Vec<V> = used
                    .into_iter()
                    .map(|(day, app, seconds)| {
                        json!({"day":day,"app":app,"name":label(db, &app),"seconds":seconds})
                    })
                    .collect();
                return Ok(
                    json!({"records":records,"music":music,"used":used,"today":date(0),"yesterday":date(1)}),
                );
            }
            "context" => {
                let ctx = self.context();
                let mut known = vec![];
                if yes(v, "learn") {
                    let mut q = db.prepare(&format!(
                        "SELECT a FROM (SELECT {ACTIVITY} AS a,at FROM listens UNION ALL SELECT context,at FROM tastes) WHERE a<>'' GROUP BY a ORDER BY max(at) DESC LIMIT 16"
                    ))?;
                    for r in q.query_map([], |r| r.get::<_, String>(0))? {
                        known.push(r?)
                    }
                }
                let name = db
                    .query_row("SELECT body FROM journal WHERE kind='name'", [], |r| {
                        r.get::<_, String>(0)
                    })
                    .unwrap_or_default();
                let mut q = db.prepare(
                    "SELECT body FROM journal WHERE kind IN ('note','learned','like','goal') AND state='' AND (until=0 OR until>strftime('%s','now')) ORDER BY sure DESC,id DESC LIMIT 40",
                )?;
                let notes = q
                    .query_map([], |r| r.get::<_, String>(0))?
                    .collect::<rusqlite::Result<Vec<_>>>()?;
                let interests = db
                    .query_row("SELECT interests FROM profile WHERE id=1", [], |r| {
                        r.get::<_, String>(0)
                    })
                    .ok();
                let mut q = db.prepare("SELECT exe,activity FROM app_activity")?;
                let mut apps = json!({});
                for row in
                    q.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))?
                {
                    let (exe, label) = row?;
                    if !known.contains(&label) {
                        known.push(label.clone());
                    }
                    apps[exe] = json!(label);
                }
                let task = db
                    .query_row(
                        "SELECT body,date(at,'unixepoch','localtime') FROM journal WHERE kind='session' ORDER BY id DESC LIMIT 1",
                        [],
                        |r| Ok(json!({"task":r.get::<_, String>(0)?,"day":r.get::<_, String>(1)?})),
                    )
                    .unwrap_or(V::Null);
                return Ok(
                    json!({"name":name,"notes":notes,"activity":ctx,"known_activities":known,"family":self.family,"interests":interests,"apps":apps,"last_task":task}),
                );
            }

            "plan" => {
                let p = &v["intent"];
                let mut usual = false;
                match text(p, "family") {
                    "on" => self.family = true,
                    "off" => self.family = false,
                    _ => {}
                }
                let activity = text(p, "activity").to_lowercase();
                if activity == "-" {
                    self.spoken.clear();
                    self.until = 0;
                } else if !activity.is_empty() {
                    self.spoken = activity.chars().take(72).collect();
                    self.until = now() + 12 * 3600;
                    db.execute(
                        "INSERT INTO journal(kind,body,at) SELECT 'session',?1,?2 WHERE ?1 IS NOT
                         (SELECT body FROM journal WHERE kind='session' AND date(at,'unixepoch','localtime')=?3 ORDER BY id DESC LIMIT 1)",
                        params![self.spoken, now(), date(0)],
                    )?;
                }
                let ctx = self.context();
                let mut action = text(p, "action");
                let mut reply = text(p, "reply").to_owned();
                let mut track = V::Null;
                let mut evidence = String::new();
                let mut topic = text(p, "topic").to_owned();
                if action == "preference" {
                    if !yes(v, "learn") {
                        reply = "Please turn on music memory in Brain first, sir.".into()
                    } else if ctx.is_empty() || topic.is_empty() {
                        reply = "What activity and style should I remember, sir?".into()
                    } else {
                        db.execute(
                            "INSERT OR REPLACE INTO tastes VALUES(?,?,?)",
                            params![ctx, topic, now()],
                        )?;
                        reply = format!("I'll remember {topic} for {ctx}, sir.");
                    }
                    action = "talk";
                }
                match action {
                    "recall" => {
                        evidence = period(
                            db,
                            p["days"].as_i64().unwrap_or(0),
                            p["span"].as_i64().unwrap_or(1),
                        )?;
                        action = "talk";
                    }
                    "remember" => {
                        if !yes(v, "learn") {
                            reply = "Music memory is off, sir. You can enable it in Brain.".into()
                        } else if ctx.is_empty() || id.is_empty() {
                            reply = "Which activity should I remember the current track for, sir?"
                                .into()
                        } else {
                            self.request(
                                db,
                                &json!({"op":"log","kind":"remember","learn":true,"track":t}),
                            )?;
                            reply = format!("I'll remember {} for {ctx}, sir.", text(t, "title"));
                        }
                        action = "talk";
                    }
                    "current" => {
                        reply = if id.is_empty() {
                            "Nothing is playing, sir.".into()
                        } else {
                            format!("{} — {}, sir.", text(t, "artist"), text(t, "title"))
                        };
                        action = "talk";
                    }
                    "search" | "usual" => {
                        let favorites = if yes(v, "learn") {
                            picks(db, &ctx, self.family)?
                        } else {
                            vec![]
                        };
                        if action == "usual" {
                            let preference = db
                                .query_row(
                                    "SELECT topic FROM tastes WHERE context=?",
                                    [&ctx],
                                    |r| r.get::<_, String>(0),
                                )
                                .ok();
                            if let Some(pref) =
                                preference.filter(|_| yes(v, "learn") && !self.family)
                            {
                                topic = pref;
                                action = "search";
                            } else if let Some(best) =
                                favorites.iter().find(|x| text(x, "id") != id)
                            {
                                track = best.clone();
                                action = "play";
                            } else {
                                usual = true;
                                action = "search"
                            }
                        }
                        if self.family && action == "search" {
                            action = "talk";
                            reply="Family mode is on, sir. Please choose an approved song, or approve one in Brain.".into();
                        }
                        if action == "search" && topic.is_empty() {
                            topic = "popular music playlist".into();
                        }
                        topic = topic.chars().take(360).collect();
                    }
                    "like" | "dislike" | "skip" | "pause" | "resume" if id.is_empty() => {
                        action = "talk";
                        reply = "There's no current track, sir.".into()
                    }
                    _ => {}
                }
                return Ok(
                    json!({"action":action,"reply":reply,"topic":topic,"track":track,"evidence":evidence,"family":self.family,"context":ctx,"usual":usual}),
                );
            }
            _ => bail!("Invalid memory operation"),
        }
        Ok(json!({}))
    }
}
fn safe(db: &Connection) -> std::path::PathBuf {
    std::path::Path::new(db.path().unwrap_or_default()).with_extension("safe")
}
/// What is forgotten must not live on in the copy.
fn unsafe_copy(db: &Connection) {
    let _ = std::fs::remove_file(safe(db));
    let _ = std::fs::remove_file(safe(db).with_extension("before-4.4"));
}
fn whole(db: &Connection) -> bool {
    db.query_row("PRAGMA quick_check(1)", [], |r| r.get::<_, String>(0)).is_ok_and(|a| a == "ok")
}
/// Opens the memory. A damaged file is set aside, never deleted, and the copy takes its place.
fn open(file: &std::path::Path) -> Result<Connection> {
    let db = Connection::open(file)?;
    if whole(&db) {
        return Ok(db);
    }
    drop(db);
    let aside = file.with_extension(format!("damaged-{}", now()));
    std::fs::rename(file, &aside)?;
    for tail in ["-wal", "-shm", "-journal"] {
        let _ = std::fs::remove_file(format!("{}{tail}", file.display()));
    }
    let copy = file.with_extension("safe");
    if copy.exists() {
        std::fs::copy(&copy, file)?;
    }
    eprintln!("The memory was damaged and is now {}. It went on from {}.", aside.display(), if copy.exists() { "the copy" } else { "nothing" });
    Ok(Connection::open(file)?)
}
fn main() -> Result<()> {
    let file = std::path::PathBuf::from(std::env::args_os().nth(1).ok_or_else(|| anyhow::anyhow!("Missing database"))?);
    let db = open(&file)?;
    db.execute_batch("PRAGMA secure_delete=ON;
      CREATE TABLE IF NOT EXISTS focus(day TEXT,app TEXT,seconds INTEGER,PRIMARY KEY(day,app));
      CREATE TABLE IF NOT EXISTS tastes(context TEXT PRIMARY KEY,topic TEXT,at INTEGER);
      CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY,interests TEXT);
      CREATE TABLE IF NOT EXISTS app_activity(exe TEXT PRIMARY KEY, activity TEXT);
      CREATE TABLE IF NOT EXISTS apps(exe TEXT PRIMARY KEY, name TEXT);
      CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,body TEXT,at INTEGER);
      CREATE INDEX IF NOT EXISTS journal_kind ON journal(kind,at);
      CREATE TABLE IF NOT EXISTS listens(day TEXT,at INTEGER,context TEXT,id TEXT,artist TEXT,title TEXT,kind TEXT);
      CREATE INDEX IF NOT EXISTS by_context ON listens(context,id);
      CREATE INDEX IF NOT EXISTS by_date ON listens(day);
      CREATE TABLE IF NOT EXISTS approved(id TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,folder TEXT,about TEXT,state TEXT,source TEXT,first INTEGER,last INTEGER);
      CREATE TABLE IF NOT EXISTS spans(id INTEGER PRIMARY KEY AUTOINCREMENT,since INTEGER,till INTEGER,project INTEGER,app TEXT);
      CREATE INDEX IF NOT EXISTS spans_time ON spans(since);")?;
    // Entries of earlier versions stay. What was told stays certain, what he picked up himself is a little less so.
    if db.prepare("SELECT source FROM journal LIMIT 1").is_err() {
        let count = |db: &Connection| db.query_row("SELECT count(*),ifnull(sum(length(body)),0) FROM journal", [], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, i64>(1)?)));
        let before = count(&db)?;
        if before.0 > 0 {
            // The file as it was stays beside it, whatever happens now.
            let old = file.with_extension("before-4.4");
            if !old.exists() {
                db.execute("VACUUM INTO ?", [old.to_string_lossy()])?;
            }
        }
        let tx = db.unchecked_transaction()?;
        tx.execute_batch(
            "ALTER TABLE journal ADD COLUMN source TEXT NOT NULL DEFAULT '';
            ALTER TABLE journal ADD COLUMN sure REAL NOT NULL DEFAULT 1;
            ALTER TABLE journal ADD COLUMN until INTEGER NOT NULL DEFAULT 0;
            ALTER TABLE journal ADD COLUMN project INTEGER NOT NULL DEFAULT 0;
            ALTER TABLE journal ADD COLUMN proof TEXT NOT NULL DEFAULT '';
            ALTER TABLE journal ADD COLUMN chat TEXT NOT NULL DEFAULT '';
            ALTER TABLE journal ADD COLUMN heard INTEGER NOT NULL DEFAULT 1;
            ALTER TABLE journal ADD COLUMN state TEXT NOT NULL DEFAULT '';
            ALTER TABLE journal ADD COLUMN next INTEGER NOT NULL DEFAULT 0;
            ALTER TABLE journal ADD COLUMN last INTEGER NOT NULL DEFAULT 0;
            UPDATE journal SET source='told' WHERE kind='note';
            UPDATE journal SET source='talk',sure=.8 WHERE kind='learned';",
        )?;
        if count(&tx)? != before {
            bail!("The memory could not be taken over and was left as it is")
        }
        tx.commit()?;
    }
    // 4.4 and 4.5 hid tasks that nobody had spoken of for 45 days. They only rested.
    db.execute("UPDATE journal SET state='paused' WHERE kind='open' AND state='over'", [])?;
    let mut state = State::default();
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let line = line?;
        let result = serde_json::from_str::<V>(&line)
            .map_err(anyhow::Error::from)
            .and_then(|v| state.request(&db, &v));
        writeln!(
            out,
            "{}",
            result.unwrap_or_else(|e| json!({"error":e.to_string()}))
        )?;
        out.flush()?;
    }
    Ok(())
}

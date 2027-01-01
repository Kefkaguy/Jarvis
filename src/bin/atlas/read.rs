//! The words inside a file, a few thousand letters at most. Nothing is ever written, and a file that only lives in the cloud is not fetched.
use std::{fs::File, io::Read, path::Path};

pub const MOST: usize = 6000;

pub fn kind(ext: &str) -> &'static str {
    match ext {
        "pdf" | "doc" | "docx" | "odt" | "rtf" | "txt" | "md" | "tex" | "epub" | "ppt" | "pptx" | "odp" | "xls" | "xlsx" | "ods" | "csv" | "pages" | "key" | "numbers" => "document",
        "png" | "jpg" | "jpeg" | "gif" | "webp" | "bmp" | "svg" | "heic" | "tif" | "tiff" | "psd" | "kra" | "ai" | "xcf" | "ico" | "raw" | "dng" => "picture",
        "mp4" | "mkv" | "mov" | "avi" | "webm" | "wmv" | "m4v" | "aep" | "prproj" => "video",
        "mp3" | "wav" | "flac" | "ogg" | "m4a" | "aac" | "opus" | "flp" | "als" | "mid" => "audio",
        "zip" | "7z" | "rar" | "gz" | "tar" | "iso" => "archive",
        "exe" | "msi" | "lnk" | "url" | "appx" => "program",
        "blend" | "fbx" | "obj" | "glb" | "gltf" | "stl" | "3mf" | "step" | "rbxl" | "rbxlx" | "rbxm" | "rbxmx" | "unity" | "uasset" => "model",
        "rs" | "py" | "js" | "ts" | "tsx" | "jsx" | "lua" | "luau" | "c" | "h" | "cpp" | "hpp" | "cs" | "java" | "kt" | "go" | "rb" | "php" | "swift" | "html" | "css" | "scss"
        | "json" | "toml" | "yaml" | "yml" | "xml" | "sql" | "sh" | "ps1" | "bat" | "ini" | "cfg" | "ipynb" | "vue" | "gd" | "glsl" | "r" | "dart" => "code",
        _ => "other",
    }
}
/// Names of files that tend to hold keys. Their inside is nobody's business, not even ours.
pub fn secret(name: &str, ext: &str) -> bool {
    matches!(ext, "pem" | "key" | "pfx" | "p12" | "kdbx" | "ppk" | "asc" | "gpg" | "env" | "crt" | "cer" | "jks" | "keystore" | "wallet")
        || name.starts_with(".env")
        || ["password", "passwort", "пароль", "пароли", "credential", "secret", "token", "id_rsa", "id_ed25519", "recovery", "seed phrase", "2fa", "backup codes", "backup-codes"]
            .iter()
            .any(|w| name.contains(w))
}
pub fn readable(ext: &str) -> bool {
    matches!(ext, "pdf" | "docx" | "pptx" | "xlsx" | "odt" | "odp" | "ods" | "epub" | "rtf" | "txt" | "md" | "tex" | "csv" | "zip") || kind(ext) == "code" && ext != "svg"
}
pub fn text(path: &Path, ext: &str, size: u64) -> String {
    let raw = match ext {
        "docx" => packed(path, |n| n == "word/document.xml"),
        "pptx" => packed(path, |n| n.starts_with("ppt/slides/slide") && n.ends_with(".xml")),
        "xlsx" => packed(path, |n| n == "xl/sharedStrings.xml"),
        "odt" | "odp" | "ods" => packed(path, |n| n == "content.xml"),
        "zip" => within(path),
        "epub" => packed(path, |n| n.ends_with(".xhtml") || n.ends_with(".html")),
        "pdf" if size < 40_000_000 => pdf(path),
        "pdf" => String::new(),
        _ => plain(path, ext),
    };
    squeeze(&raw)
}
fn plain(path: &Path, ext: &str) -> String {
    let mut raw = vec![];
    if File::open(path).and_then(|f| f.take(MOST as u64 * 4).read_to_end(&mut raw)).is_err() || raw.iter().take(2000).filter(|b| **b == 0).count() > 2 && !raw.starts_with(&[0xff, 0xfe]) {
        return String::new();
    }
    let text = if raw.starts_with(&[0xff, 0xfe]) {
        String::from_utf16_lossy(&raw[2..].chunks_exact(2).map(|b| u16::from_le_bytes([b[0], b[1]])).collect::<Vec<_>>())
    } else {
        String::from_utf8_lossy(&raw).into_owned()
    };
    match ext {
        "html" | "xml" => bare(&text),
        "rtf" => text.split('\\').map(|p| p.split_once(' ').map_or("", |x| x.1)).collect::<Vec<_>>().join(" "),
        _ => text,
    }
}
/// What lies in an archive, by name. Nothing is unpacked.
fn within(path: &Path) -> String {
    let Some(zip) = File::open(path).ok().and_then(|f| zip::ZipArchive::new(std::io::BufReader::new(f)).ok()) else { return String::new() };
    zip.file_names().filter(|n| !n.ends_with('/')).take(400).map(|n| n.rsplit('/').next().unwrap_or(n)).collect::<Vec<_>>().join(" ")
}
/// Office files are zip archives of XML. A file that claims to be small and unpacks without end is cut off.
fn packed(path: &Path, wanted: impl Fn(&str) -> bool) -> String {
    let Some(mut zip) = File::open(path).ok().and_then(|f| zip::ZipArchive::new(std::io::BufReader::new(f)).ok()) else {
        return String::new();
    };
    let mut names: Vec<String> = zip.file_names().filter(|n| wanted(n)).map(str::to_owned).collect();
    names.sort_by_key(|n| (n.len(), n.clone()));
    let mut out = String::new();
    for name in names.iter().take(40) {
        let mut raw = vec![];
        if let Ok(f) = zip.by_name(name) {
            let _ = f.take(600_000).read_to_end(&mut raw);
        }
        out.push_str(&bare(&String::from_utf8_lossy(&raw)));
        out.push('\n');
        if out.len() > MOST * 3 {
            break;
        }
    }
    out
}
fn bare(text: &str) -> String {
    let (mut out, mut inside, mut tag) = (String::with_capacity(text.len() / 2), false, String::new());
    for c in text.chars() {
        match c {
            '<' => {
                inside = true;
                tag.clear();
            }
            '>' if inside => {
                inside = false;
                // Word cuts words into runs, so only what ends a paragraph or a cell makes a gap.
                if !(tag.starts_with("w:") || tag.starts_with("/w:") || tag.starts_with("a:") || tag.starts_with("/a:")) || tag == "/w:p" || tag == "/a:p" || tag.starts_with("w:tab") || tag.starts_with("w:br") {
                    out.push(' ');
                }
            }
            _ if inside => {
                if tag.len() < 24 {
                    tag.push(c)
                }
            }
            _ => out.push(c),
        }
    }
    out.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", "\"").replace("&apos;", "'").replace("&nbsp;", " ")
}
/// The reader gives up loudly on odd files, so it does that where nobody is hurt.
fn pdf(path: &Path) -> String {
    let path = path.to_owned();
    std::thread::Builder::new()
        .stack_size(16 << 20)
        .spawn(move || std::panic::catch_unwind(|| pdf_extract::extract_text(&path).unwrap_or_default()).unwrap_or_default())
        .ok()
        .and_then(|t| t.join().ok())
        .unwrap_or_default()
}
fn squeeze(text: &str) -> String {
    let (mut out, mut gap, mut n) = (String::new(), true, 0);
    for c in text.chars() {
        if c.is_whitespace() || c.is_control() || c == '\u{fffd}' {
            if !gap {
                out.push(' ');
                n += 1;
            }
            gap = true;
        } else {
            out.push(c);
            gap = false;
            n += 1;
        }
        if n >= MOST {
            break;
        }
    }
    out
}

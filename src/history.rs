//! How often each application was opened, kept only on this computer.

use std::{
    collections::HashMap,
    fs, io,
    path::{Path, PathBuf},
};

const LIMIT: usize = 500;

pub fn path() -> PathBuf {
    crate::home().join(".local/share/emaus/historico.tsv")
}

/// Missing files and malformed lines are ignored.
pub fn load(path: &Path) -> HashMap<String, u64> {
    let bytes = fs::read(path).unwrap_or_default();
    String::from_utf8_lossy(&bytes)
        .lines()
        .filter_map(|line| {
            let (count, action) = line.split_once('\t')?;
            Some((action.to_string(), count.parse().ok()?))
        })
        .collect()
}

pub fn record(path: &Path, action: &str) -> io::Result<()> {
    if action.contains(['\n', '\t']) {
        return Ok(());
    }
    let mut history = load(path);
    let count = history.entry(action.to_string()).or_default();
    *count = count.saturating_add(1);
    let mut entries: Vec<_> = history.into_iter().collect();
    entries.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    // Keep the entry just used even when the list is full of frequent ones.
    while entries.len() > LIMIT {
        let last = entries.iter().rposition(|e| e.0 != action).unwrap_or(0);
        entries.remove(last);
    }
    let text: String = entries
        .iter()
        .map(|(action, count)| format!("{count}\t{action}\n"))
        .collect();
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir)?;
    }
    let temporary = path.with_extension(format!("tmp{}", std::process::id()));
    // Usage history is private: only the owner may read it.
    {
        use std::io::Write;
        use std::os::unix::fs::OpenOptionsExt;
        let mut file = fs::OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(0o600)
            .open(&temporary)?;
        file.write_all(text.as_bytes())?;
    }
    fs::rename(&temporary, path)
}

pub fn clear(path: &Path) -> io::Result<()> {
    match fs::remove_file(path) {
        Err(error) if error.kind() != io::ErrorKind::NotFound => Err(error),
        _ => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn counts_bounds_and_clears() {
        let dir = std::env::temp_dir().join(format!("emaus-history-{}", std::process::id()));
        let file = dir.join("sub/historico.tsv");
        assert!(load(&file).is_empty());
        record(&file, "app:a.desktop").unwrap();
        record(&file, "app:a.desktop").unwrap();
        assert_eq!(load(&file)["app:a.desktop"], 2);
        fs::write(&file, b"lixo\n9\tapp:b.desktop\nx\ty\n\xff\xfe\n").unwrap();
        assert_eq!(load(&file).len(), 1);
        let full: String = (0..600).map(|i| format!("7\tapp:{i}\n")).collect();
        fs::write(&file, full).unwrap();
        record(&file, "app:novo").unwrap();
        let history = load(&file);
        assert_eq!((history.len(), history["app:novo"]), (LIMIT, 1));
        clear(&file).unwrap();
        clear(&file).unwrap();
        fs::remove_dir_all(dir).unwrap();
    }
}

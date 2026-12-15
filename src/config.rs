//! Preferences written by src/settings.py that also affect the search backend.

use std::{env, fs, path::PathBuf};

pub struct Config {
    pub system_files: bool,
    pub history: bool,
}

fn path() -> PathBuf {
    env::var_os("XDG_CONFIG_HOME")
        .filter(|v| !v.is_empty())
        .map_or_else(|| crate::home().join(".config"), PathBuf::from)
        .join("emaus/config.ini")
}

pub fn load() -> Config {
    parse(&String::from_utf8_lossy(
        &fs::read(path()).unwrap_or_default(),
    ))
}

fn parse(text: &str) -> Config {
    // Same defaults as settings.py: anything but an explicit "false" is on.
    let enabled = |key: &str| {
        !text
            .lines()
            .filter_map(|line| line.split_once('='))
            .any(|(k, value)| k.trim() == key && value.trim() == "false")
    };
    Config {
        system_files: enabled("arquivos_sistema"),
        history: enabled("historico"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_switches_and_defaults() {
        let config = parse("");
        assert!(config.system_files && config.history);
        let config = parse("[emaus]\narquivos_sistema = false\nhistorico=talvez\n");
        assert!(!config.system_files && config.history);
    }
}

//! `emaus --check`: verifies the installation without changing anything.

use std::{
    env, fs,
    io::Read,
    path::Path,
    process::{Command, Stdio},
};

enum Level {
    Ok,
    Warning,
    Failure,
}

fn in_path(program: &str) -> bool {
    env::split_paths(&env::var_os("PATH").unwrap_or_default())
        .any(|dir| dir.join(program).is_file())
}

fn succeeds(program: &str, args: &[&str]) -> bool {
    Command::new(program)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|status| status.success())
}

fn is_pdf(path: &Path) -> bool {
    let mut magic = [0u8; 5];
    fs::File::open(path)
        .and_then(|mut file| file.read_exact(&mut magic))
        .is_ok()
        && &magic == b"%PDF-"
}

/// Prints one line per item and returns whether nothing essential is missing.
pub fn run() -> bool {
    let mut healthy = true;
    let mut report = |passed: bool, otherwise: Level, label: &str, hint: &str| {
        let level = if passed { Level::Ok } else { otherwise };
        match level {
            Level::Ok => println!("OK     {label}"),
            Level::Warning => println!("AVISO  {label}: {hint}"),
            Level::Failure => {
                healthy = false;
                println!("FALHA  {label}: {hint}");
            }
        }
    };
    let gtk = "import gi\ngi.require_version('Gtk','4.0')\ngi.require_version('Adw','1')\n\
               from gi.repository import Adw, Gtk\n\
               assert (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) >= (1, 6)";
    report(
        succeeds("/usr/bin/python3", &["-c", gtk]),
        Level::Failure,
        "Interface GTK 4/Libadwaita",
        "instale python3-gobject, gtk4 e libadwaita 1.6 ou mais recente",
    );
    for program in ["gtk-launch", "xdg-open"] {
        report(
            in_path(program),
            Level::Failure,
            program,
            "comando essencial ausente",
        );
    }
    for program in [
        "zenity",
        "notify-send",
        "pdftotext",
        "pdftoppm",
        "wl-copy",
        "wl-paste",
        "gdbus",
        "systemctl",
        "gnome-session-quit",
    ] {
        report(
            in_path(program),
            Level::Warning,
            program,
            "recurso opcional indisponível",
        );
    }
    report(
        !crate::apps("").is_empty(),
        Level::Failure,
        "Aplicativos instalados",
        "nenhum arquivo .desktop encontrado; confira XDG_DATA_DIRS",
    );
    let root = crate::app_root();
    report(
        root.join("data/biblia.tsv").is_file(),
        Level::Failure,
        "Bíblia padrão",
        "data/biblia.tsv ausente; restaure-o com git checkout -- data",
    );
    // Page viewer only: both PDFs are optional and supplied by the user.
    for pdf in ["biblia-at.pdf", "biblia-nt.pdf"] {
        let path = root.join(pdf);
        report(
            !path.exists() || is_pdf(&path),
            Level::Warning,
            pdf,
            "não é um PDF válido",
        );
    }
    report(
        crate::daily_verse().is_some(),
        Level::Warning,
        "Versículo do dia",
        "nenhum versículo disponível; confira data/biblia.tsv",
    );
    let home = crate::home();
    let data = env::var_os("XDG_DATA_HOME")
        .filter(|v| !v.is_empty())
        .map_or_else(|| home.join(".local/share"), Into::into);
    let state = home.join(".local/share/emaus/leitura.json");
    report(
        !state.exists()
            || succeeds(
                "/usr/bin/python3",
                &[
                    "-c",
                    "import json,sys; sys.exit(not isinstance(json.load(open(sys.argv[1])), dict))",
                    &state.to_string_lossy(),
                ],
            ),
        Level::Failure,
        "Dados de leitura",
        "leitura.json corrompido",
    );
    for (file, label) in [
        (home.join(".local/bin/emaus"), "Comando emaus"),
        (
            data.join("applications/io.github.emaus.Launcher.desktop"),
            "Lançador desktop",
        ),
        (
            data.join("icons/hicolor/scalable/apps/io.github.emaus.Launcher.svg"),
            "Ícone",
        ),
        (
            home.join(".config/systemd/user/emaus-versiculo.timer"),
            "Agendamento diário",
        ),
    ] {
        // exists() follows links, so a dangling command link is reported.
        report(
            file.exists(),
            Level::Warning,
            label,
            "execute /usr/bin/python3 install.py",
        );
    }
    healthy
}

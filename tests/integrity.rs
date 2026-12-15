//! Runs the real executable in a temporary home. Every external program is a
//! stub that only logs its arguments, so nothing is opened, copied or shut down.

use std::{
    fs,
    os::unix::fs::PermissionsExt,
    path::{Path, PathBuf},
    process::{Command, Output, Stdio},
    sync::atomic::{AtomicU32, Ordering},
    thread,
    time::Duration,
};

const STUBS: [&str; 9] = [
    "gtk-launch",
    "xdg-open",
    "zenity",
    "notify-send",
    "wl-copy",
    "gdbus",
    "systemctl",
    "gnome-session-quit",
    "date",
];

struct Sandbox {
    root: PathBuf,
}

impl Sandbox {
    fn new() -> Self {
        static NEXT: AtomicU32 = AtomicU32::new(0);
        let root = std::env::temp_dir().join(format!(
            "emaus-integrity-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        let sandbox = Self { root };
        fs::create_dir_all(sandbox.path("bin")).unwrap();
        fs::create_dir_all(sandbox.path("home/.local/share/applications")).unwrap();
        for program in STUBS {
            sandbox.stub(
                program,
                "for a in \"${0##*/}\" \"$@\"; do printf '%s|' \"$a\"; done >>\"$EMAUS_LOG\"\n\
                 printf '\\n' >>\"$EMAUS_LOG\"",
            );
        }
        for (id, name) in [
            ("alfa", "Alfa"),
            ("beta", "Beta"),
            ("terminal", "Terminal de Teste"),
        ] {
            sandbox.write(
                &format!("home/.local/share/applications/{id}.desktop"),
                &format!("[Desktop Entry]\nType=Application\nName={name}\nExec={id}\n"),
            );
        }
        sandbox
    }
    fn path(&self, relative: &str) -> PathBuf {
        self.root.join(relative)
    }
    fn write(&self, relative: &str, content: &str) {
        let path = self.path(relative);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(path, content).unwrap();
    }
    fn stub(&self, program: &str, script: &str) {
        let path = self.path("bin").join(program);
        fs::write(&path, format!("#!/bin/sh\n{script}\n")).unwrap();
        fs::set_permissions(path, fs::Permissions::from_mode(0o755)).unwrap();
    }
    fn command(&self, args: &[&str]) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_rudra-rs"));
        command
            .args(args)
            .env_clear()
            .env("HOME", self.path("home"))
            .env("PATH", self.path("bin"))
            .env("XDG_DATA_DIRS", self.path("vazio"))
            .env("LANG", "pt_BR.UTF-8")
            .env("EMAUS_LOG", self.path("log"));
        command
    }
    fn run(&self, args: &[&str]) -> Output {
        self.command(args).output().unwrap()
    }
    fn search(&self, query: &str) -> Vec<[String; 4]> {
        let output = self.run(&["--search", query]);
        assert!(output.status.success(), "busca falhou: {query:?}");
        let text = String::from_utf8(output.stdout).expect("saída não é UTF-8");
        let mut fields: Vec<_> = text.split('\0').map(String::from).collect();
        assert_eq!(fields.pop().as_deref(), Some(""), "saída sem terminador");
        assert_eq!(fields.len() % 4, 0, "registro incompleto: {query:?}");
        fields
            .chunks(4)
            .map(|chunk| chunk.to_vec().try_into().unwrap())
            .collect()
    }
    /// Activates and waits until a stub logs a call.
    fn activate(&self, action: &str) -> String {
        let _ = fs::remove_file(self.path("log"));
        assert!(self.run(&["--activate", action]).status.success());
        for _ in 0..100 {
            let log = fs::read_to_string(self.path("log")).unwrap_or_default();
            if log.ends_with('\n') {
                return log.trim_end().into();
            }
            thread::sleep(Duration::from_millis(20));
        }
        panic!("nenhum programa chamado por {action}");
    }
}

impl Drop for Sandbox {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.root);
    }
}

fn names(items: &[[String; 4]]) -> Vec<&str> {
    items.iter().map(|item| item[0].as_str()).collect()
}

/// Fixture applications only: system-wide Flatpaks are visible to the sandbox.
fn fixtures(items: &[[String; 4]]) -> Vec<&str> {
    names(items)
        .into_iter()
        .filter(|name| ["Alfa", "Beta", "Terminal de Teste"].contains(name))
        .collect()
}

#[test]
fn every_query_keeps_the_output_protocol() {
    let sandbox = Sandbox::new();
    for query in [
        "",
        " ",
        ":",
        "::",
        "!:",
        ".",
        ">",
        "=",
        "= 1/0",
        "app:",
        "arq:",
        "dir:",
        "sis:",
        "web:",
        "cmd:",
        "ação 🙂",
        "(((((",
        "1+1",
        "config",
        "cb",
        "emaus",
        "biblia",
        "versiculo",
        "aleatorio",
        "limpar histórico",
        "g ",
        "%s\\n",
    ] {
        for item in sandbox.search(query) {
            assert!(!item[0].is_empty(), "título vazio em {query:?}");
            assert!(
                item[3].contains(':'),
                "ação inválida em {query:?}: {item:?}"
            );
        }
    }
}

#[test]
fn finds_applications_with_and_without_flag() {
    let sandbox = Sandbox::new();
    let mut all = fixtures(&sandbox.search("")).join(",");
    assert_eq!(all, "Alfa,Beta,Terminal de Teste");
    all = fixtures(&sandbox.search("app:")).join(",");
    assert_eq!(all, "Alfa,Beta,Terminal de Teste");
    for query in [
        "terminal",
        "TERMINAL",
        "app: terminal",
        "aplicativo: Terminal",
    ] {
        assert_eq!(
            sandbox.search(query)[0][3],
            "app:terminal.desktop",
            "{query}"
        );
    }
    assert!(fixtures(&sandbox.search("app: terminal")).len() == 1);
}

#[test]
fn every_help_command_is_searchable() {
    let sandbox = Sandbox::new();
    let help = sandbox.search("help:");
    assert!(help.len() > 15);
    for item in help {
        let query = item[3].strip_prefix("query:").expect("ajuda sem consulta");
        sandbox.search(&format!("{query}x"));
    }
}

#[test]
fn opening_an_application_promotes_it_until_history_is_cleared() {
    let sandbox = Sandbox::new();
    assert_eq!(
        sandbox.activate("app:beta.desktop"),
        "gtk-launch|beta.desktop|"
    );
    let items = sandbox.search("");
    assert_eq!(
        (items[0][0].as_str(), items[0][1].as_str()),
        ("Beta", "Mais usado")
    );
    assert_eq!(fixtures(&items), ["Beta", "Alfa", "Terminal de Teste"]);
    sandbox.write(
        "home/.config/emaus/config.ini",
        "[emaus]\nhistorico=false\n",
    );
    assert_eq!(fixtures(&sandbox.search(""))[0], "Alfa");
    sandbox.activate("app:alfa.desktop");
    fs::remove_file(sandbox.path("home/.config/emaus/config.ini")).unwrap();
    assert_eq!(fixtures(&sandbox.search(""))[0], "Beta");
    sandbox.run(&["--activate", "history-clear:"]);
    assert_eq!(fixtures(&sandbox.search(""))[0], "Alfa");
}

#[test]
fn failed_launch_is_reported_and_not_remembered() {
    let sandbox = Sandbox::new();
    sandbox.stub("gtk-launch", "exit 1");
    assert!(sandbox
        .activate("app:alfa.desktop")
        .starts_with("zenity|--error|"));
    assert!(!sandbox
        .path("home/.local/share/emaus/historico.tsv")
        .exists());
}

#[test]
fn actions_call_only_the_expected_program() {
    let sandbox = Sandbox::new();
    for (action, expected) in [
        (
            "open:https://example.org/?q=a%20b",
            "xdg-open|https://example.org/?q=a%20b|",
        ),
        ("sys:suspend", "systemctl|suspend|"),
        ("sys:logout", "gnome-session-quit|--logout|"),
        ("sys:reboot", "gnome-session-quit|--reboot|"),
        ("sys:poweroff", "gnome-session-quit|--power-off|"),
    ] {
        assert_eq!(sandbox.activate(action), expected);
    }
    assert!(sandbox
        .activate("sys:lock")
        .contains("org.gnome.ScreenSaver.Lock"));
    let revealed = sandbox.activate("reveal:/tmp/it's a b.txt");
    assert!(
        revealed.contains("['file:///tmp/it%27s%20a%20b.txt']"),
        "{revealed}"
    );
    sandbox.stub("gdbus", "exit 1");
    assert_eq!(sandbox.activate("reveal:/tmp/x.txt"), "xdg-open|/tmp|");
}

#[test]
fn unknown_actions_do_nothing() {
    let sandbox = Sandbox::new();
    for action in [
        "",
        "nada",
        "sys:",
        "sys:rm -rf",
        "sys:poweroff;x",
        "settings:",
    ] {
        assert!(sandbox.run(&["--activate", action]).status.success());
    }
    thread::sleep(Duration::from_millis(200));
    assert!(!sandbox.path("log").exists());
}

#[test]
fn calculator_result_is_copied() {
    let sandbox = Sandbox::new();
    sandbox.stub(
        "wl-copy",
        "IFS= read -r x || :; printf '%s\\n' \"$x\" >\"$EMAUS_LOG\"",
    );
    let item = &sandbox.search("(1,5+2)*2")[0];
    assert_eq!((item[0].as_str(), item[3].as_str()), ("7", "copy:7"));
    assert_eq!(sandbox.search("= 7/2")[0][3], "copy:3,5");
    assert_eq!(sandbox.activate("copy:3,5"), "3,5");
}

#[test]
fn system_files_can_be_excluded() {
    let sandbox = Sandbox::new();
    sandbox.write("home/passwd-pessoal.txt", "");
    let query = "arq: passwd";
    assert!(sandbox
        .search(query)
        .iter()
        .any(|item| item[3] == "open:/etc/passwd"));
    sandbox.write("home/.config/emaus/config.ini", "arquivos_sistema=false\n");
    assert_eq!(names(&sandbox.search(query)), ["passwd-pessoal.txt"]);
}

#[test]
fn corrupt_user_files_never_break_the_search() {
    let sandbox = Sandbox::new();
    let garbage = b"\xff\xfe\0lixo\t\n\t\n9\n[[[=";
    for file in [
        "home/.local/share/emaus/historico.tsv",
        "home/.local/share/emaus/biblia.tsv",
        "home/.config/emaus/config.ini",
        "home/.local/share/applications/quebrado.desktop",
    ] {
        sandbox.write(file, "");
        fs::write(sandbox.path(file), garbage).unwrap();
    }
    for query in ["", "alfa", "versiculo", "aleatorio"] {
        assert!(!sandbox.search(query).is_empty(), "{query}");
    }
}

#[test]
fn search_ends_when_the_interface_closes() {
    let sandbox = Sandbox::new();
    let mut child = sandbox
        .command(&["--search", "a"])
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    drop(child.stdout.take());
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    assert!(output.stderr.is_empty());
}

#[test]
fn check_reports_a_missing_installation_without_creating_files() {
    let sandbox = Sandbox::new();
    fs::remove_file(sandbox.path("bin/gtk-launch")).unwrap();
    let output = sandbox.run(&["--check"]);
    let text = String::from_utf8_lossy(&output.stdout);
    assert_eq!(output.status.code(), Some(1), "{text}");
    assert!(text.contains("FALHA  gtk-launch"));
    assert!(text.contains("OK     Aplicativos instalados"));
    assert!(text.contains("AVISO  Comando emaus"));
    assert!(!sandbox.path("home/.local/share/emaus").exists());
    sandbox.write("home/.local/share/emaus/leitura.json", "{quebrado");
    let output = sandbox.run(&["--check"]);
    assert!(String::from_utf8_lossy(&output.stdout).contains("FALHA  Dados de leitura"));
}

#[test]
fn project_files_are_consistent() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let version = Sandbox::new().run(&["--version"]).stdout;
    let version = String::from_utf8(version).unwrap();
    assert_eq!(
        version.trim(),
        format!("Emaús {}", env!("CARGO_PKG_VERSION"))
    );
    let svg = fs::read_to_string(root.join("assets/io.github.emaus.Launcher.svg")).unwrap();
    assert!(svg.trim_start().starts_with("<svg") && svg.trim_end().ends_with("</svg>"));
    for file in [
        "src/settings.py",
        "src/ui.py",
        "src/bible_ui.py",
        "install.py",
    ] {
        let script = "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())";
        let status = Command::new("/usr/bin/python3")
            .args(["-c", script])
            .arg(root.join(file))
            .status()
            .unwrap();
        assert!(status.success(), "{file}");
    }
}

mod calc;
mod check;
mod config;
mod history;

use std::{
    env, fs,
    path::{Path, PathBuf},
    process::{Command, Stdio},
};

type Item = (String, String, String, String);

fn home() -> PathBuf {
    env::var_os("HOME").map(PathBuf::from).unwrap_or_default()
}
// The release executable lives in <app>/target/release in both source and bundles.
fn app_root() -> PathBuf {
    env::current_exe()
        .ok()
        .and_then(|path| path.parent()?.parent()?.parent().map(Path::to_path_buf))
        .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")))
}

fn dialog(args: &[&str]) -> Option<String> {
    let output = Command::new("zenity").args(args).output().ok()?;
    if output.status.success() {
        Some(
            String::from_utf8_lossy(&output.stdout)
                .trim_end()
                .to_string(),
        )
    } else {
        None
    }
}
fn notify(message: &str) {
    let _ = Command::new("zenity")
        // Messages may carry paths or errors: show them as plain text, not markup.
        .args(["--error", "--no-markup", "--title=Emaús", "--text", message])
        .status();
}
fn open(target: &str) {
    if let Err(e) = Command::new("xdg-open").arg(target).spawn() {
        notify(&e.to_string());
    }
}
fn is_binary(path: &Path) -> bool {
    use std::io::Read;
    let mut magic = [0u8; 4];
    path.is_file()
        && fs::File::open(path)
            .and_then(|mut file| file.read_exact(&mut magic))
            .is_ok()
        && &magic == b"\x7fELF"
}
fn copy(text: &str) {
    use std::io::Write;
    match Command::new("wl-copy").stdin(Stdio::piped()).spawn() {
        Ok(mut child) => {
            if let Some(mut input) = child.stdin.take() {
                let _ = input.write_all(text.as_bytes());
            }
            if !child.wait().map(|s| s.success()).unwrap_or(false) {
                notify("Não foi possível copiar para a área de transferência.");
            }
        }
        Err(e) => notify(&format!("wl-copy indisponível: {e}")),
    }
}
fn encode(s: &str) -> String {
    s.bytes()
        .map(|b| {
            if b.is_ascii_alphanumeric() || b"-_.~".contains(&b) {
                (b as char).to_string()
            } else {
                format!("%{b:02X}")
            }
        })
        .collect()
}
// Lowercase and drop Latin accents, so "musica" matches "Música".
fn fold(text: &str) -> String {
    text.chars()
        .flat_map(char::to_lowercase)
        .map(|c| match c {
            'á' | 'à' | 'â' | 'ã' | 'ä' => 'a',
            'é' | 'è' | 'ê' | 'ë' => 'e',
            'í' | 'ì' | 'î' | 'ï' => 'i',
            'ó' | 'ò' | 'ô' | 'õ' | 'ö' => 'o',
            'ú' | 'ù' | 'û' | 'ü' => 'u',
            'ç' => 'c',
            'ñ' => 'n',
            other => other,
        })
        .collect()
}
// Lower is better. Both arguments must already be folded.
fn rank(name: &str, query: &str) -> u8 {
    if name == query {
        0
    } else if name.starts_with(query) {
        1
    } else if name.contains(query) {
        2
    } else {
        3
    }
}
// Locale suffixes used by desktop entries, most specific first.
fn locales() -> Vec<String> {
    let value = ["LC_ALL", "LC_MESSAGES", "LANG"]
        .iter()
        .find_map(|key| env::var(key).ok().filter(|v| !v.is_empty()))
        .unwrap_or_default();
    locale_names(&value)
}
fn locale_names(value: &str) -> Vec<String> {
    let full = value.split(['.', '@']).next().unwrap_or_default();
    let mut names = Vec::new();
    if !full.is_empty() && full != "C" && full != "POSIX" {
        names.push(full.to_string());
        if let Some((language, _)) = full.split_once('_') {
            names.push(language.to_string());
        }
    }
    names
}
// Directories from XDG_DATA_DIRS, plus Flatpak exports the session may omit.
fn data_dirs() -> Vec<PathBuf> {
    let dirs = env::var("XDG_DATA_DIRS")
        .ok()
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| "/usr/local/share:/usr/share".into());
    let mut paths: Vec<_> = dirs
        .split(':')
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .collect();
    paths.push(home().join(".local/share/flatpak/exports/share"));
    paths.push(PathBuf::from("/var/lib/flatpak/exports/share"));
    paths.push(PathBuf::from("/var/lib/snapd/desktop"));
    paths
}
const MOST_USED: usize = 5;

fn apps(query: &str) -> Vec<Item> {
    let mut paths = vec![env::var_os("XDG_DATA_HOME")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| home().join(".local/share"))];
    paths.extend(data_dirs());
    let mut seen = std::collections::HashSet::new();
    let mut entries = Vec::new();
    for dir in paths {
        let root = dir.join("applications");
        scan_apps(&root, &root, query, &mut seen, &mut entries);
    }
    let q = fold(query);
    let history = if config::load().history {
        history::load(&history::path())
    } else {
        Default::default()
    };
    entries.sort_by_cached_key(|item| {
        let name = fold(&item.0);
        let uses = history.get(&item.3).copied().unwrap_or(0);
        (rank(&name, &q), std::cmp::Reverse(uses), name)
    });
    if q.is_empty() {
        // Only the first few stand out; the rest go back to alphabetical order.
        let used = entries
            .iter()
            .take(MOST_USED)
            .take_while(|item| history.contains_key(&item.3))
            .count();
        for item in &mut entries[..used] {
            item.1 = "Mais usado".into();
        }
        entries[used..].sort_by_cached_key(|item| fold(&item.0));
    }
    entries
}
fn scan_apps(
    root: &Path,
    dir: &Path,
    query: &str,
    seen: &mut std::collections::HashSet<String>,
    out: &mut Vec<Item>,
) {
    let q = fold(query);
    let locales = locales();
    let Ok(files) = fs::read_dir(dir) else { return };
    for file in files.flatten() {
        let path = file.path();
        if file.file_type().map(|t| t.is_dir()).unwrap_or(false) {
            scan_apps(root, &path, query, seen, out);
            continue;
        }
        if path.extension().and_then(|x| x.to_str()) != Some("desktop") {
            continue;
        }
        let id = path
            .strip_prefix(root)
            .unwrap_or(&path)
            .to_string_lossy()
            .replace('/', "-");
        if seen.contains(&id) {
            continue;
        }
        // A broken or unreadable entry must not shadow a valid one elsewhere.
        let Ok(bytes) = fs::read(&path) else {
            continue;
        };
        seen.insert(id.clone());
        let content = String::from_utf8_lossy(&bytes);
        let Some((name, search_fields, icon)) = parse_desktop(&content, &locales) else {
            continue;
        };
        if fold(&format!("{name} {search_fields} {id}")).contains(&q) {
            out.push((name, "Aplicativo".into(), icon, format!("app:{id}")));
        }
    }
}
// Returns display name, extra searchable text and icon of a visible application.
fn parse_desktop(content: &str, locales: &[String]) -> Option<(String, String, String)> {
    let mut in_group = false;
    let mut name = "";
    let mut localized: Option<(usize, &str)> = None;
    let mut search_fields = String::new();
    let mut app = false;
    let mut icon = "application-x-executable";
    for line in content.lines().map(str::trim) {
        if line.starts_with('[') {
            in_group = line == "[Desktop Entry]";
            continue;
        }
        if !in_group || line.starts_with('#') {
            continue;
        }
        let Some((key, value)) = line.split_once('=') else {
            continue;
        };
        let (key, value) = (key.trim(), value.trim());
        let (base, locale) = match key.strip_suffix(']').and_then(|k| k.split_once('[')) {
            Some((base, locale)) => (base, Some(locale)),
            None => (key, None),
        };
        match (base, locale) {
            ("Name", None) => name = value,
            ("Name", Some(locale)) => {
                if let Some(index) = locales.iter().position(|l| l == locale) {
                    if localized.map_or(true, |(best, _)| index < best) {
                        localized = Some((index, value));
                    }
                }
            }
            ("Icon", None) if !value.is_empty() => icon = value,
            ("Type", None) => app = value == "Application",
            ("Hidden" | "NoDisplay", None) if value == "true" => return None,
            _ => {}
        }
        if matches!(base, "Name" | "GenericName" | "Keywords")
            || (base == "Exec" && locale.is_none())
        {
            search_fields.push(' ');
            search_fields.push_str(value);
        }
    }
    let name = localized.map_or(name, |(_, value)| value);
    (app && !name.is_empty()).then(|| (name.into(), search_fields, icon.into()))
}
// Visit non-hidden entries below a directory, without following symbolic links.
fn walk(root: &Path, visit: &mut dyn FnMut(&str, &Path, fs::FileType)) {
    let mut stack = vec![root.to_path_buf()];
    while let Some(dir) = stack.pop() {
        let Ok(entries) = fs::read_dir(dir) else {
            continue;
        };
        for entry in entries.flatten() {
            let name = entry.file_name();
            let name = name.to_string_lossy();
            if name.starts_with('.') {
                continue;
            }
            let Ok(kind) = entry.file_type() else {
                continue;
            };
            let path = entry.path();
            visit(&name, &path, kind);
            if kind.is_dir() {
                stack.push(path);
            }
        }
    }
}
// AppImages are portable files and may not have a desktop entry.
fn appimage(
    name: &str,
    path: &Path,
    kind: fs::FileType,
    folded: &str,
    query: &str,
) -> Option<Item> {
    (kind.is_file() && folded.ends_with(".appimage") && folded.contains(query)).then(|| {
        (
            name.into(),
            "AppImage".into(),
            "application-x-executable".into(),
            format!("appimage:{}", path.display()),
        )
    })
}
fn scan_appimages(dir: &Path, query: &str, out: &mut Vec<Item>) {
    let q = fold(query);
    walk(dir, &mut |name, path, kind| {
        out.extend(appimage(name, path, kind, &fold(name), &q));
    });
}
// Verses imported by the user, or else the bundled public domain Bible.
fn bible_text() -> Option<String> {
    fs::read_to_string(home().join(".local/share/emaus/biblia.tsv"))
        .ok()
        .filter(|text| !text.trim().is_empty())
        .or_else(|| fs::read_to_string(app_root().join("data/biblia.tsv")).ok())
}
fn daily_verse() -> Option<(String, String)> {
    let content = bible_text()?;
    let verses: Vec<_> = content
        .lines()
        .filter_map(|line| line.split_once('\t'))
        .collect();
    if verses.is_empty() {
        return None;
    }
    let date = Command::new("date").arg("+%Y %j").output().ok()?;
    let output = std::str::from_utf8(&date.stdout).ok()?;
    let mut fields = output.split_whitespace();
    let year: usize = fields.next()?.parse().ok()?;
    let day: usize = fields.next()?.parse().ok()?;
    let previous_year = year.checked_sub(1)?;
    let ordinal =
        365 * previous_year + previous_year / 4 - previous_year / 100 + previous_year / 400 + day;
    let (reference, text) = verses[ordinal % verses.len()];
    Some((reference.into(), text.into()))
}
fn random_verse() -> Option<(String, String)> {
    use std::io::Read;
    let content = bible_text()?;
    let verses: Vec<_> = content
        .lines()
        .filter_map(|line| line.split_once('\t'))
        .collect();
    if verses.is_empty() {
        return None;
    }
    let mut bytes = [0u8; 8];
    fs::File::open("/dev/urandom")
        .ok()?
        .read_exact(&mut bytes)
        .ok()?;
    let (reference, text) = verses[(u64::from_ne_bytes(bytes) % verses.len() as u64) as usize];
    Some((reference.into(), text.into()))
}
fn random_verse_result() -> Item {
    match random_verse() {
        Some((reference, text)) => (
            format!("Versículo aleatório: {reference}"),
            text,
            "accessories-dictionary".into(),
            format!("verse-random:{reference}"),
        ),
        None => verse_result(),
    }
}
fn verse_result() -> Item {
    match daily_verse() {
        Some((reference, text)) => (
            format!("Versículo do dia: {reference}"),
            text,
            "accessories-dictionary".into(),
            "verse:".into(),
        ),
        None => (
            "Bíblia não configurada".into(),
            "Importe uma Bíblia licenciada; consulte o README".into(),
            "dialog-information".into(),
            "verse:".into(),
        ),
    }
}
#[derive(Clone, Copy)]
enum FileKind {
    All,
    File,
    Directory,
}

// Installed files outside the home directory.
const SYSTEM_ROOTS: [&str; 4] = ["/opt", "/usr", "/etc", "/srv"];

fn files(query: &str, kind: FileKind) -> Vec<Item> {
    let mut results = scan_files(&home(), query, kind);
    results.extend(system_files(query, kind, 200 - results.len()));
    results
}
fn system_files(query: &str, kind: FileKind, limit: usize) -> Vec<Item> {
    if !config::load().system_files {
        return Vec::new();
    }
    let mut matches = Matches::new(query, kind);
    for root in SYSTEM_ROOTS {
        walk(Path::new(root), &mut |name, path, kind| {
            matches.add(name, &fold(name), path, kind)
        });
    }
    matches.best(limit)
}
fn scan_files(root: &Path, query: &str, kind: FileKind) -> Vec<Item> {
    let mut matches = Matches::new(query, kind);
    walk(root, &mut |name, path, kind| {
        matches.add(name, &fold(name), path, kind)
    });
    matches.best(200)
}
// Collects matching paths and ranks them: best name match, then fewest levels,
// with dependency directories last.
struct Matches {
    query: String,
    kind: FileKind,
    found: Vec<((u8, bool, usize, String), Item)>,
}
impl Matches {
    fn new(query: &str, kind: FileKind) -> Self {
        Self {
            query: fold(query),
            kind,
            found: Vec::new(),
        }
    }
    fn add(&mut self, name: &str, folded: &str, path: &Path, kind: fs::FileType) {
        if !folded.contains(&self.query) {
            return;
        }
        let (is_dir, is_file) = if kind.is_symlink() {
            // Only matching links are resolved; broken links are skipped.
            match fs::metadata(path) {
                Ok(target) => (target.is_dir(), target.is_file()),
                Err(_) => return,
            }
        } else {
            (kind.is_dir(), kind.is_file())
        };
        if !match self.kind {
            FileKind::All => is_dir || is_file,
            FileKind::File => is_file,
            FileKind::Directory => is_dir,
        } {
            return;
        }
        let stem = folded.rsplit_once('.').map_or(folded, |(stem, _)| stem);
        let score = rank(folded, &self.query).min(rank(stem, &self.query));
        let dependency = path
            .components()
            .any(|c| c.as_os_str() == "node_modules" || c.as_os_str() == "vendor");
        let p = path.to_string_lossy().into_owned();
        let icon = if is_dir { "folder" } else { "text-x-generic" };
        self.found.push((
            (score, dependency, path.components().count(), p.clone()),
            (name.into(), p.clone(), icon.into(), format!("open:{p}")),
        ));
        // Keep memory bounded for very short queries.
        if self.found.len() >= 4000 {
            self.trim(400);
        }
    }
    fn trim(&mut self, limit: usize) {
        self.found.sort_by(|a, b| a.0.cmp(&b.0));
        self.found.truncate(limit);
    }
    fn best(mut self, limit: usize) -> Vec<Item> {
        self.trim(limit);
        self.found.into_iter().map(|(_, item)| item).collect()
    }
}
fn help_results(filter: &str) -> Vec<Item> {
    let commands = [
        ("app:", "Listar ou pesquisar aplicativos", "app: "),
        ("arq:", "Pesquisar arquivos pelo nome", "arq: "),
        ("dir:", "Pesquisar diretórios pelo nome", "dir: "),
        ("web:", "Pesquisar no Google", "web: "),
        ("yt:", "Pesquisar no YouTube", "yt: "),
        ("ddg:", "Pesquisar no DuckDuckGo", "ddg: "),
        ("wiki:", "Pesquisar na Wikipédia", "wiki: "),
        ("cmd:", "Executar comando no shell", "cmd: "),
        (
            "sis:",
            "Bloquear, suspender, reiniciar ou desligar",
            "sis: ",
        ),
        ("= conta", "Calcular e copiar o resultado", "= "),
        (
            "config",
            "Tema, tamanho da fonte e outras preferências",
            "config",
        ),
        (
            "limpar historico",
            "Esquecer aplicativos mais usados",
            "limpar historico",
        ),
        ("biblia", "Abrir Bíblia offline", "biblia"),
        ("versiculo", "Ver versículo do dia", "versiculo"),
        ("aleatorio", "Sortear versículo bíblico", "aleatorio"),
        ("emaus", "Abrir Lucas 24:13–35", "emaus"),
        ("cb", "Editar área de transferência", "cb"),
        (". texto", "Pesquisar arquivos e diretórios", ". "),
        ("> comando", "Executar comando no shell", "> "),
        ("g / yt / ddg / w texto", "Atalhos de pesquisa na web", "g "),
        (
            "!: / help: / ajuda:",
            "Listar ou filtrar comandos",
            "help: ",
        ),
    ];
    let filter = filter.to_lowercase();
    commands
        .into_iter()
        .filter(|(name, desc, _)| format!("{name} {desc}").to_lowercase().contains(&filter))
        .map(|(name, desc, query)| {
            (
                name.into(),
                desc.into(),
                "help-browser".into(),
                format!("query:{query}"),
            )
        })
        .collect()
}
fn calculation(expression: &str) -> Option<Item> {
    let value = calc::format(calc::evaluate(expression)?);
    Some((
        value.clone(),
        format!("{} · copiar resultado", expression.trim()),
        "accessories-calculator".into(),
        format!("copy:{value}"),
    ))
}
// GNOME asks for confirmation before ending the session, restarting or powering off.
fn system_actions(filter: &str) -> Vec<Item> {
    let filter = fold(filter);
    [
        (
            "Bloquear tela",
            "Pede a senha para voltar",
            "system-lock-screen-symbolic",
            "lock",
        ),
        (
            "Suspender",
            "Mantém a sessão na memória",
            "weather-clear-night-symbolic",
            "suspend",
        ),
        (
            "Encerrar sessão",
            "Pede confirmação",
            "system-log-out-symbolic",
            "logout",
        ),
        (
            "Reiniciar",
            "Pede confirmação",
            "system-reboot-symbolic",
            "reboot",
        ),
        (
            "Desligar",
            "Pede confirmação",
            "system-shutdown-symbolic",
            "poweroff",
        ),
    ]
    .into_iter()
    .filter(|(name, ..)| fold(name).contains(&filter))
    .map(|(name, description, icon, action)| {
        (
            name.into(),
            description.into(),
            icon.into(),
            format!("sys:{action}"),
        )
    })
    .collect()
}
fn system_command(action: &str) -> Option<&'static [&'static str]> {
    Some(match action {
        "lock" => &[
            "gdbus",
            "call",
            "--session",
            "--dest",
            "org.gnome.ScreenSaver",
            "--object-path",
            "/org/gnome/ScreenSaver",
            "--method",
            "org.gnome.ScreenSaver.Lock",
        ],
        "suspend" => &["systemctl", "suspend"],
        "logout" => &["gnome-session-quit", "--logout"],
        "reboot" => &["gnome-session-quit", "--reboot"],
        "poweroff" => &["gnome-session-quit", "--power-off"],
        _ => return None,
    })
}

// Emits partial results as soon as they are ready and returns the final ones,
// so slow file scans never delay installed applications.
fn search(query: &str, emit: &mut dyn FnMut(Vec<Item>)) -> Vec<Item> {
    let q = query.trim();
    if q.eq_ignore_ascii_case("biblia") || q.eq_ignore_ascii_case("bíblia") {
        return vec![(
            "Ler a Bíblia".into(),
            "Bíblia Portuguesa Mundial · favoritos, capítulos lidos e trechos salvos".into(),
            "accessories-dictionary".into(),
            "bible:".into(),
        )];
    }
    if q.eq_ignore_ascii_case("emaus") || q.eq_ignore_ascii_case("emaús") {
        return vec![(
            "Emaús — Lucas 24:13–35".into(),
            "Os discípulos no caminho de Emaús".into(),
            "web-browser".into(),
            "open:https://ebible.org/porbrbsl/LUK24.htm".into(),
        )];
    }
    if q.eq_ignore_ascii_case("aleatorio") || q.to_lowercase() == "aleatório" {
        return vec![random_verse_result()];
    }
    if q.eq_ignore_ascii_case("versiculo") || q.eq_ignore_ascii_case("versículo") {
        return vec![verse_result()];
    }
    if ["config", "configuracoes", "preferencias", "tema", "temas"].contains(&fold(q).as_str()) {
        emit(vec![(
            "Preferências do Emaús".into(),
            "Tema, tamanho da fonte, janela e busca".into(),
            "preferences-system-symbolic".into(),
            "settings:".into(),
        )]);
    }
    if fold(q) == "limpar historico" {
        return vec![(
            "Limpar histórico".into(),
            "Esquecer aplicativos mais usados".into(),
            "edit-clear-all-symbolic".into(),
            "history-clear:".into(),
        )];
    }
    if let Some(expression) = q.strip_prefix('=') {
        return calculation(expression).into_iter().collect();
    }
    if let Some((prefix, text)) = q.split_once(':') {
        let text = text.trim();
        let prefix = prefix.trim().to_lowercase();
        match prefix.as_str() {
            "!" | "help" | "ajuda" => return help_results(text),
            "versiculo" | "versículo"
                if text.eq_ignore_ascii_case("aleatorio") || text.to_lowercase() == "aleatório" =>
            {
                return vec![random_verse_result()]
            }
            "arq" | "arquivo" => {
                return if text.is_empty() {
                    vec![]
                } else {
                    files(text, FileKind::File)
                }
            }
            "dir" | "diretorio" | "diretório" | "pasta" => {
                return if text.is_empty() {
                    vec![]
                } else {
                    files(text, FileKind::Directory)
                }
            }
            "app" | "aplicativo" => {
                emit(apps(text));
                let mut images = Vec::new();
                scan_appimages(&home(), text, &mut images);
                images.sort_by_key(|item| fold(&item.0));
                return images;
            }
            "web" | "google" | "g" | "youtube" | "yt" | "ddg" | "wikipedia" | "wikipédia"
            | "wiki" | "w" => {
                let (name, url) = match prefix.as_str() {
                    "youtube" | "yt" => {
                        ("YouTube", "https://www.youtube.com/results?search_query=")
                    }
                    "ddg" => ("DuckDuckGo", "https://duckduckgo.com/?q="),
                    "wikipedia" | "wikipédia" | "wiki" | "w" => {
                        ("Wikipédia", "https://pt.wikipedia.org/w/index.php?search=")
                    }
                    _ => ("Google", "https://www.google.com/search?q="),
                };
                return if text.is_empty() {
                    vec![]
                } else {
                    vec![(
                        format!("Pesquisar no {name}: {text}"),
                        "Abrir no navegador padrão".into(),
                        "web-browser".into(),
                        format!("open:{url}{}", encode(text)),
                    )]
                };
            }
            "sis" | "sistema" => return system_actions(text),
            "cmd" | "comando" => {
                return if text.is_empty() {
                    vec![]
                } else {
                    vec![(
                        format!("Executar: {text}"),
                        "Comando no shell".into(),
                        "utilities-terminal".into(),
                        format!("cmd:{text}"),
                    )]
                }
            }
            _ => {}
        }
    }
    if let Some(x) = q.strip_prefix('.') {
        return if x.trim().is_empty() {
            vec![]
        } else {
            files(x.trim(), FileKind::All)
        };
    }
    if let Some(x) = q.strip_prefix('>') {
        return if x.trim().is_empty() {
            vec![]
        } else {
            vec![(
                format!("Executar: {}", x.trim()),
                "Comando no shell".into(),
                "utilities-terminal".into(),
                format!("cmd:{}", x.trim()),
            )]
        };
    }
    if q == "cb" {
        return vec![(
            "Editar área de transferência".into(),
            "Editar texto e copiar novamente".into(),
            "edit-paste".into(),
            "clipboard:".into(),
        )];
    }
    if let Some((prefix, text)) = q.split_once(' ') {
        let web = match prefix {
            "g" => Some(("Google", "https://www.google.com/search?q=")),
            "yt" => Some(("YouTube", "https://www.youtube.com/results?search_query=")),
            "ddg" => Some(("DuckDuckGo", "https://duckduckgo.com/?q=")),
            "w" => Some(("Wikipédia", "https://pt.wikipedia.org/w/index.php?search=")),
            _ => None,
        };
        if let Some((name, url)) = web {
            if !text.trim().is_empty() {
                return vec![(
                    format!("Pesquisar no {name}: {}", text.trim()),
                    "Abrir no navegador".into(),
                    "web-browser".into(),
                    format!("open:{url}{}", encode(text.trim())),
                )];
            }
        }
    }
    let mut instant = Vec::new();
    if calc::looks_like_expression(q) {
        instant.extend(calculation(q));
    }
    instant.extend(apps(q));
    if q.chars().count() >= 4 {
        instant.extend(system_actions(q));
    }
    emit(instant);
    if q.is_empty() {
        let mut images = Vec::new();
        scan_appimages(&home(), q, &mut images);
        images.sort_by_key(|item| fold(&item.0));
        return images;
    }
    let folded_query = fold(q);
    let mut images = Vec::new();
    let mut matches = Matches::new(q, FileKind::All);
    walk(&home(), &mut |name, path, kind| {
        let folded = fold(name);
        match appimage(name, path, kind, &folded, &folded_query) {
            Some(item) => images.push(item),
            None => matches.add(name, &folded, path, kind),
        }
    });
    images.sort_by_key(|item| fold(&item.0));
    images.extend(matches.best(30));
    for (name, url) in [
        ("Google", "https://www.google.com/search?q="),
        ("YouTube", "https://www.youtube.com/results?search_query="),
    ] {
        images.push((
            format!("Pesquisar no {name}: {q}"),
            "Abrir no navegador padrão".into(),
            "web-browser".into(),
            format!("open:{url}{}", encode(q)),
        ));
    }
    emit(images);
    system_files(q, FileKind::All, 30)
}

// Runs a short command to completion; explains failures to the user.
fn run(command: &mut Command, failure: &str) -> bool {
    match command.stdout(Stdio::null()).status() {
        Ok(status) if status.success() => true,
        Ok(_) => {
            notify(failure);
            false
        }
        Err(error) => {
            notify(&format!("{failure} {error}"));
            false
        }
    }
}
fn remember(action: &str) {
    if !config::load().history {
        return;
    }
    if let Err(error) = history::record(&history::path(), action) {
        eprintln!("Não foi possível gravar o histórico: {error}");
    }
}
// Show a file selected in the file manager, or its folder when that is unsupported.
fn reveal(path: &Path) {
    let uri: Vec<_> = path.to_string_lossy().split('/').map(encode).collect();
    let shown = Command::new("gdbus")
        .args([
            "call",
            "--session",
            "--dest",
            "org.freedesktop.FileManager1",
            "--object-path",
            "/org/freedesktop/FileManager1",
            "--method",
            "org.freedesktop.FileManager1.ShowItems",
            &format!("['file://{}']", uri.join("/")),
            "",
        ])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|status| status.success());
    if !shown {
        if let Some(folder) = path.parent() {
            open(&folder.to_string_lossy());
        }
    }
}

fn show_verse(title: &str, text: &str) {
    let mut command = Command::new("/usr/bin/python3");
    command
        .arg("-c")
        .arg(concat!(
            include_str!("settings.py"),
            "\n",
            include_str!("bible_ui.py")
        ))
        .arg(app_root())
        .arg("--verse")
        .arg(title)
        .arg(text);
    if let Ok(executable) = env::current_exe() {
        command.env("EMAUS_EXECUTABLE", executable);
    }
    if let Err(error) = command.spawn() {
        notify(&format!("Não foi possível abrir o versículo: {error}"));
    }
}

fn activate(value: &str) {
    if value == "bible:" {
        if let Ok(executable) = env::current_exe() {
            let _ = Command::new(executable).arg("--bible").spawn();
        }
    } else if let Some(path) = value.strip_prefix("appimage:") {
        match Command::new(path).spawn() {
            Ok(_) => remember(value),
            Err(e) => notify(&e.to_string()),
        }
    } else if let Some(reference) = value.strip_prefix("verse-random:") {
        let content = bible_text().unwrap_or_default();
        if let Some((_, text)) = content
            .lines()
            .filter_map(|line| line.split_once('\t'))
            .find(|(r, _)| *r == reference)
        {
            show_verse(&format!("Versículo aleatório: {reference}"), text);
        } else {
            notify("Versículo não encontrado na Bíblia importada.");
        }
    } else if value == "verse:" {
        let (title, text, _, _) = verse_result();
        show_verse(&title, &text);
    } else if let Some(id) = value.strip_prefix("app:") {
        let data_dirs = env::join_paths(data_dirs()).unwrap_or_default();
        if run(
            Command::new("gtk-launch")
                .env("XDG_DATA_DIRS", data_dirs)
                .arg(id),
            "Não foi possível abrir o aplicativo.",
        ) {
            remember(value);
        }
    } else if let Some(text) = value.strip_prefix("copy:") {
        copy(text);
    } else if let Some(path) = value.strip_prefix("reveal:") {
        reveal(Path::new(path));
    } else if let Some(action) = value.strip_prefix("sys:") {
        if let Some([program, args @ ..]) = system_command(action) {
            run(
                Command::new(program).args(args),
                "Não foi possível executar a ação do sistema.",
            );
        }
    } else if value == "history-clear:" {
        if let Err(error) = history::clear(&history::path()) {
            notify(&format!("Não foi possível limpar o histórico: {error}"));
        }
    } else if let Some(target) = value.strip_prefix("open:") {
        let path = Path::new(target);
        // Binaries have no viewer, so show where they are.
        if is_binary(path) {
            reveal(path);
        } else {
            open(target);
        }
    } else if let Some(command) = value.strip_prefix("cmd:") {
        if let Err(e) = Command::new("sh").args(["-c", command]).spawn() {
            notify(&e.to_string());
        }
    } else if value == "clipboard:" {
        match Command::new("wl-paste").arg("--no-newline").output() {
            Ok(o) if o.status.success() => {
                let text = String::from_utf8_lossy(&o.stdout);
                if let Some(edited) = dialog(&[
                    "--entry",
                    "--title=Clipboard",
                    "--text=Editar e copiar",
                    "--entry-text",
                    &text,
                ]) {
                    copy(&edited);
                }
            }
            _ => notify("Não foi possível ler a área de transferência Wayland."),
        }
    }
}

// Runs the chapter reader, opened at `reference` ("Livro 1:2") when given.
fn open_bible(reference: Option<&str>, activation_token: Option<&str>) {
    let mut command = Command::new("/usr/bin/python3");
    if let Ok(executable) = env::current_exe() {
        command.env("EMAUS_EXECUTABLE", executable);
    }
    // Lets the compositor focus the window opened from a notification click.
    if let Some(token) = activation_token {
        command.env("XDG_ACTIVATION_TOKEN", token);
    }
    command
        .arg("-c")
        .arg(concat!(
            include_str!("settings.py"),
            "\n",
            include_str!("bible_ui.py")
        ))
        .arg(app_root());
    if let Some(reference) = reference {
        command.arg("--chapter").arg(reference);
    }
    if let Err(error) = command.status() {
        eprintln!("Não foi possível abrir a Bíblia: {error}");
    }
}

// Shows the daily verse and waits for a click, which opens the Bible at the verse.
// The reader runs before returning: the systemd unit would otherwise stop it.
fn notify_verse(reference: &str, text: &str) {
    // Notification bodies are markup: verse text from the imported file is escaped.
    let escape = |value: &str| {
        value
            .replace('&', "&amp;")
            .replace('<', "&lt;")
            .replace('>', "&gt;")
    };
    let title = format!("Versículo do dia: {reference}");
    let body = escape(text);
    // notify-send writes the chosen action to stdout and, through fd 3, the
    // activation token; the shell sends that token to stderr.
    let output = Command::new("sh")
        .args([
            "-c",
            "exec notify-send --activation-token-fd=3 \"$@\" 3>&2 2>/dev/null",
            "sh",
            "--app-name=Emaús",
            "--icon=io.github.emaus.Launcher",
            "--hint=string:desktop-entry:io.github.emaus.Biblia",
            "--action=default=Abrir na Bíblia",
            // Ends options: a title or text starting with "-" is not read as one.
            "--",
            &title,
            &body,
        ])
        .output();
    match output {
        Ok(output) if String::from_utf8_lossy(&output.stdout).trim() == "default" => {
            let token = String::from_utf8_lossy(&output.stderr).trim().to_string();
            open_bible(
                Some(reference),
                Some(&token).filter(|t| !t.is_empty()).map(|t| t.as_str()),
            );
        }
        Ok(_) => {}
        Err(error) => eprintln!("Não foi possível mostrar a notificação: {error}"),
    }
}

fn write_items(items: Vec<Item>) {
    use std::io::Write;
    let mut data = Vec::new();
    for (name, description, icon, action) in items {
        for field in [name, description, icon, action] {
            data.extend_from_slice(field.as_bytes());
            data.push(0);
        }
    }
    let mut out = std::io::stdout().lock();
    // The interface closed the pipe: there is nobody left to search for.
    if out.write_all(&data).and_then(|_| out.flush()).is_err() {
        std::process::exit(0);
    }
}

fn main() {
    let mut args = env::args().skip(1);
    match args.next().as_deref() {
        Some("--search") => {
            let query = args.next().unwrap_or_default();
            let last = search(&query, &mut write_items);
            write_items(last);
        }
        Some("--bible") => open_bible(args.next().as_deref(), None),
        Some("--notify-verse") => {
            if let Some((reference, text)) = daily_verse() {
                notify_verse(&reference, &text);
            } else {
                let _ = Command::new("notify-send")
                    .args([
                        "--app-name=Emaús",
                        "Bíblia não configurada",
                        "Importe uma Bíblia para ler o versículo diário.",
                    ])
                    .status();
            }
        }
        Some("--check") => std::process::exit(i32::from(!check::run())),
        Some("--version") => println!("Emaús {}", env!("CARGO_PKG_VERSION")),
        Some("--activate") => activate(&args.next().unwrap_or_default()),
        _ => {
            let executable = env::current_exe().expect("executável indisponível");
            match Command::new("/usr/bin/python3")
                .arg("-c")
                .arg(concat!(
                    include_str!("settings.py"),
                    "\n",
                    include_str!("ui.py")
                ))
                .arg(executable)
                .status()
            {
                Ok(status) if status.success() => {}
                Ok(status) => {
                    eprintln!("Interface GTK encerrou com {status}");
                    std::process::exit(1);
                }
                Err(e) => {
                    eprintln!("Não foi possível iniciar interface GTK: {e}");
                    std::process::exit(1);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn search(query: &str) -> Vec<Item> {
        let mut items = Vec::new();
        let last = super::search(query, &mut |chunk| items.extend(chunk));
        items.extend(last);
        items
    }

    #[test]
    fn emits_applications_before_scanning_files() {
        let mut chunks = Vec::new();
        super::search("zzz-sem-aplicativo", &mut |chunk| chunks.push(chunk));
        assert!(chunks[0].is_empty());
        assert!(chunks[1].iter().any(|item| item.2 == "web-browser"));
    }

    #[test]
    fn lists_every_application_without_flag() {
        let all = apps("").len();
        let mut first = None;
        super::search("", &mut |chunk| {
            first.get_or_insert(chunk.len());
        });
        assert_eq!(first, Some(all));
    }

    #[test]
    fn parses_localized_and_spaced_desktop_entries() {
        let entry = "[Desktop Entry] \nType = Application\nName = Calculator\n\
                     Name[pt]=Calc\nName[pt_BR]=Calculadora\nIcon = calc\n\
                     [Desktop Action x]\nName=Other\nNoDisplay=true\n";
        let names = locale_names("pt_BR.UTF-8");
        assert_eq!(names, ["pt_BR", "pt"]);
        let (name, fields, icon) = parse_desktop(entry, &names).unwrap();
        assert_eq!((name.as_str(), icon.as_str()), ("Calculadora", "calc"));
        assert!(fields.contains("Calculator"));
        assert_eq!(parse_desktop(entry, &[]).unwrap().0, "Calculator");
        assert!(locale_names("C.UTF-8").is_empty());
    }

    #[test]
    fn ranks_matches_and_ignores_accents() {
        assert_eq!(fold("MÚSICA"), "musica");
        let dir = std::env::temp_dir().join(format!("emaus-rank-test-{}", std::process::id()));
        fs::create_dir_all(dir.join("node_modules")).unwrap();
        for file in ["minha ação.txt", "Ação.txt", "node_modules/ação.txt"] {
            fs::write(dir.join(file), "").unwrap();
        }
        let names: Vec<_> = scan_files(&dir, "acao", FileKind::File)
            .into_iter()
            .map(|item| item.1.replace(dir.to_str().unwrap(), ""))
            .collect();
        assert_eq!(
            names,
            ["/Ação.txt", "/node_modules/ação.txt", "/minha ação.txt"]
        );
        fs::remove_dir_all(dir).unwrap();
    }
    #[test]
    fn encodes_utf8_and_reserved_characters() {
        assert_eq!(encode("ação & x"), "a%C3%A7%C3%A3o%20%26%20x");
    }

    #[test]
    fn routes_web_and_command_results() {
        let web = search("g pão & café");
        assert_eq!(web.len(), 1);
        assert_eq!(web[0].2, "web-browser");
        assert_eq!(
            web[0].3,
            "open:https://www.google.com/search?q=p%C3%A3o%20%26%20caf%C3%A9"
        );
        let command = search("> printf teste");
        assert_eq!(command[0].3, "cmd:printf teste");
        assert!(search(">").is_empty());
    }

    #[test]
    fn reads_desktop_icon_and_hides_hidden_apps() {
        let dir = std::env::temp_dir().join(format!("rudra-rs-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        fs::write(
            dir.join("shown.desktop"),
            "[Desktop Entry]\nType=Application\nName=Visible\nIcon=example-icon\n",
        )
        .unwrap();
        fs::write(
            dir.join("hidden.desktop"),
            "[Desktop Entry]\nType=Application\nName=Hidden\nNoDisplay=true\n",
        )
        .unwrap();
        let mut seen = std::collections::HashSet::new();
        let mut entries = Vec::new();
        scan_apps(&dir, &dir, "", &mut seen, &mut entries);
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].2, "example-icon");
        assert_eq!(entries[0].3, "app:shown.desktop");
        fs::remove_dir_all(dir).unwrap();
    }
    #[test]
    fn finds_portable_appimages_without_following_hidden_directories() {
        let dir = std::env::temp_dir().join(format!("emaus-appimage-test-{}", std::process::id()));
        fs::create_dir_all(dir.join("Apps")).unwrap();
        fs::create_dir_all(dir.join(".hidden")).unwrap();
        fs::write(dir.join("Apps/Editor.AppImage"), "").unwrap();
        fs::write(dir.join(".hidden/Editor.AppImage"), "").unwrap();
        let mut entries = Vec::new();
        scan_appimages(&dir, "editor", &mut entries);
        assert_eq!(entries.len(), 1);
        assert!(entries[0].3.ends_with("Apps/Editor.AppImage"));
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn bible_link_points_to_road_to_emmaus() {
        let result = search("emaús");
        assert!(result[0].0.contains("Lucas 24:13–35"));
        assert!(result[0].3.contains("porbrbsl/LUK24"));
    }
    #[test]
    fn filters_files_and_directories_case_insensitively() {
        let dir = std::env::temp_dir().join(format!("emaus-files-test-{}", std::process::id()));
        fs::create_dir_all(dir.join("Relatorio Pasta")).unwrap();
        fs::write(dir.join("Relatorio.PDF"), "").unwrap();
        let files = scan_files(&dir, "RELATORIO", FileKind::File);
        let folders = scan_files(&dir, "relatorio", FileKind::Directory);
        assert_eq!(files.len(), 1);
        assert_eq!(files[0].0, "Relatorio.PDF");
        assert_eq!(folders.len(), 1);
        assert_eq!(folders[0].0, "Relatorio Pasta");
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn matches_localized_application_names_in_both_cases() {
        let dir = std::env::temp_dir().join(format!("emaus-localized-test-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        fs::write(
            dir.join("editor.desktop"),
            "[Desktop Entry]\nType=Application\nName=Writer\nName[pt_BR]=Editor de Texto\n",
        )
        .unwrap();
        for query in ["editor de texto", "EDITOR DE TEXTO"] {
            let mut seen = std::collections::HashSet::new();
            let mut entries = Vec::new();
            scan_apps(&dir, &dir, query, &mut seen, &mut entries);
            assert_eq!(entries.len(), 1);
            assert_eq!(entries[0].3, "app:editor.desktop");
        }
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn routes_explicit_web_and_shell_prefixes() {
        assert_eq!(
            search("YT: Café")[0].3,
            "open:https://www.youtube.com/results?search_query=Caf%C3%A9"
        );
        assert_eq!(search("CMD: printf oi")[0].3, "cmd:printf oi");
        assert!(search("arq: ").is_empty());
        assert!(search("dir:").is_empty());
    }
    #[test]
    fn help_lists_and_filters_commands() {
        let help = search("!:");
        assert!(help
            .iter()
            .any(|item| item.0 == "arq:" && item.3 == "query:arq: "));
        assert!(help.iter().any(|item| item.0 == "versiculo"));
        assert_eq!(search("HELP: YouTube")[0].0, "yt:");
        assert_eq!(search("ajuda: executar").len(), 2);
    }
}

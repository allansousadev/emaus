"""Preferences shared by the launcher and the Bible reader.

main.rs prepends this file to each interface, so it has no imports of its own
modules. The search backend reads the same file (see src/config.rs).
"""
import os
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk

# key: (label, color scheme, palette). Only "gnome" keeps the system's choices;
# without a palette, the accent color still comes from GNOME.
# Palette: window, surface, text, accent, text over accent.
THEMES = {
    "gnome": ("Seguir o GNOME", "DEFAULT", None),
    "claro": ("Claro", "FORCE_LIGHT", None),
    "escuro": ("Escuro", "FORCE_DARK", None),
    "emaus": ("Emaús", "FORCE_DARK", ("#10263a", "#1a354d", "#f4ead6", "#f7c77d", "#2a1c05")),
    "sepia": ("Sépia", "FORCE_LIGHT", ("#f6eddc", "#fdf7ea", "#3b2d1b", "#8a5a1e", "#ffffff")),
    "oliveira": ("Oliveira", "FORCE_DARK", ("#18211b", "#233028", "#e6eee4", "#9fcf9a", "#0f1f10")),
    "ametista": ("Ametista", "FORCE_DARK", ("#1f1a2b", "#2c253c", "#ece6f7", "#c4a7f2", "#211238")),
    "preto": ("Preto (OLED)", "FORCE_DARK", ("#000000", "#161616", "#f2f2f2", "#8ab4f8", "#06182f")),
}
DENSITIES = {"confortavel": "Confortável", "compacta": "Compacta"}
SIZES = {"pequena": ("Pequena", 640, 460), "media": ("Média", 760, 580), "grande": ("Grande", 960, 720)}
FONT_MIN, FONT_MAX = 11, 24
DEFAULTS = {
    "tema": "gnome",
    "fonte": 15,
    "densidade": "confortavel",
    "janela": "media",
    "animacoes": True,
    "atalhos": True,
    "arquivos_sistema": True,
    "historico": True,
}
CHOICES = {"tema": THEMES, "densidade": DENSITIES, "janela": SIZES}


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "emaus" / "config.ini"


def parse_setting(key, text):
    """Convert stored text; invalid values fall back to the default."""
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return {"true": True, "false": False}.get(text, default)
    if isinstance(default, int):
        try:
            return max(FONT_MIN, min(FONT_MAX, int(text)))
        except ValueError:
            return default
    return text if text in CHOICES[key] else default


def load_settings():
    settings = dict(DEFAULTS)
    try:
        lines = config_path().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return settings
    for line in lines:
        key, equals, value = line.partition("=")
        key = key.strip()
        if equals and key in DEFAULTS:
            settings[key] = parse_setting(key, value.strip())
    return settings


def save_settings(settings):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "[emaus]\n"
    for key in DEFAULTS:
        value = settings[key]
        text += f"{key}={str(value).lower() if isinstance(value, bool) else value}\n"
    temporary = path.with_name(f"config.ini.{os.getpid()}")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def theme_css(settings):
    palette = THEMES[settings["tema"]][2]
    if palette is None:
        return ""
    window, surface, text, accent, over_accent = palette
    colors = {"accent-color": accent, "accent-bg-color": accent, "accent-fg-color": over_accent}
    for name in ("window", "dialog", "headerbar", "sidebar"):
        colors[f"{name}-bg-color"] = window
        colors[f"{name}-fg-color"] = text
    for name in ("view", "popover", "card"):
        colors[f"{name}-bg-color"] = surface
        colors[f"{name}-fg-color"] = text
    colors["headerbar-backdrop-color"] = window
    return ":root {" + "".join(f" --{name}: {value};" for name, value in colors.items()) + " }\n"


def accent_hex(settings):
    palette = THEMES[settings["tema"]][2]
    if palette:
        return palette[3]
    manager = Adw.StyleManager.get_default()
    color = manager.get_accent_color().to_standalone_rgba(manager.get_dark())
    return "#%02x%02x%02x" % tuple(round(part * 255) for part in (color.red, color.green, color.blue))


class Appearance:
    """Applies the theme and, for the launcher, the generated style sheet."""

    def __init__(self, extra_css=lambda settings: ""):
        self.extra_css = extra_css
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def apply(self, settings):
        scheme = THEMES[settings["tema"]][1]
        Adw.StyleManager.get_default().set_color_scheme(getattr(Adw.ColorScheme, scheme))
        self.provider.load_from_string(theme_css(settings) + self.extra_css(settings))


class Preferences(Adw.PreferencesDialog):
    """Every change is applied and saved immediately through `changed`."""

    def __init__(self, settings, changed, clear_history):
        super().__init__(title="Preferências", search_enabled=False)
        self.settings = settings
        self.changed = changed
        self.rows = {}
        self.page = Adw.PreferencesPage()
        self.add(self.page)

        group = self.group("Aparência")
        self.combo(group, "tema", "Tema", {key: value[0] for key, value in THEMES.items()})
        font = Adw.SpinRow.new_with_range(FONT_MIN, FONT_MAX, 1)
        font.set_title("Tamanho da fonte")
        font.set_subtitle("Também com Ctrl + e Ctrl −")
        font.set_value(settings["fonte"])
        font.connect("notify::value", lambda row, _: self.update("fonte", round(row.get_value())))
        self.rows["fonte"] = font
        group.add(font)
        self.combo(group, "densidade", "Espaçamento da lista", DENSITIES)
        self.combo(group, "janela", "Tamanho da janela", {key: value[0] for key, value in SIZES.items()})
        self.switch(group, "animacoes", "Animar resultados")
        self.switch(group, "atalhos", "Mostrar atalhos de teclado")

        group = self.group("Busca")
        self.switch(group, "arquivos_sistema", "Incluir arquivos do sistema", "/opt, /usr, /etc e /srv")
        self.switch(group, "historico", "Destacar aplicativos mais usados", "O histórico fica só neste computador")

        group = self.group("Dados")
        for title, action in (("Limpar histórico", clear_history), ("Restaurar preferências padrão", self.restore)):
            row = Adw.ButtonRow(title=title)
            row.connect("activated", lambda _row, call=action: call())
            group.add(row)

    def group(self, title):
        group = Adw.PreferencesGroup(title=title)
        self.page.add(group)
        return group

    def combo(self, group, key, title, options):
        keys = list(options)
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new(list(options.values())))
        row.set_selected(keys.index(self.settings[key]))
        row.connect("notify::selected", lambda row, _: self.update(key, keys[row.get_selected()]))
        self.rows[key] = row
        group.add(row)

    def switch(self, group, key, title, subtitle=""):
        row = Adw.SwitchRow(title=title, subtitle=subtitle)
        row.set_active(self.settings[key])
        row.connect("notify::active", lambda row, _: self.update(key, row.get_active()))
        self.rows[key] = row
        group.add(row)

    def update(self, key, value):
        if self.settings[key] != value:
            self.settings[key] = value
            self.changed()

    def restore(self):
        for key, value in DEFAULTS.items():
            row = self.rows[key]
            if key in CHOICES:
                row.set_selected(list(CHOICES[key]).index(value))
            elif isinstance(value, bool):
                row.set_active(value)
            else:
                row.set_value(value)

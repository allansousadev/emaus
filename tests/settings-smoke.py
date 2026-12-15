"""Check preferences: storage, validation, every theme and the live dialog."""
import os
import tempfile
from unittest.mock import patch

config = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = config.name
from support import BINARY, load_interface

ui = load_interface("ui", BINARY)
assert ui.load_settings() == ui.DEFAULTS
assert ui.DEFAULTS["tema"] == "gnome", "O padrão deve seguir o GNOME"
assert ui.theme_css(ui.DEFAULTS) == ""

path = ui.config_path()
path.parent.mkdir(parents=True)
path.write_bytes(b"\xff[lixo\ntema=inexistente\nfonte=999\nanimacoes=talvez\njanela=grande\nx=1\n")
settings = ui.load_settings()
assert settings == {**ui.DEFAULTS, "fonte": ui.FONT_MAX, "janela": "grande"}
path.write_text("fonte=abc\n")
assert ui.load_settings() == ui.DEFAULTS
changed = {**ui.DEFAULTS, "tema": "sepia", "fonte": 18, "historico": False}
ui.save_settings(changed)
assert ui.load_settings() == changed
assert list(path.parent.iterdir()) == [path], "Arquivo temporário esquecido"
ui.save_settings(ui.DEFAULTS)


def luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


for key, (label, scheme, palette) in ui.THEMES.items():
    assert label and hasattr(ui.Adw.ColorScheme, scheme), key
    if palette:
        window, surface, text, accent, over_accent = palette
        for pair in ((window, text), (surface, text), (accent, over_accent), (window, accent)):
            assert contrast(*pair) >= 4.5, (key, pair)

app = ui.Emaus()
assert app.register(None)
manager = ui.Adw.StyleManager.get_default()
assert manager.get_color_scheme() == ui.Adw.ColorScheme.DEFAULT
errors = []
app.appearance.provider.connect("parsing-error", lambda _p, _s, error: errors.append(error.message))
for theme in ui.THEMES:
    for size in (ui.FONT_MIN, ui.FONT_MAX):
        for density in ui.DENSITIES:
            app.appearance.apply({**ui.DEFAULTS, "tema": theme, "fonte": size, "densidade": density})
assert not errors, errors
app.appearance.apply(app.settings)

window = ui.Launcher(app)
window.present()


def advance(milliseconds):
    loop = ui.GLib.MainLoop()
    ui.GLib.timeout_add(milliseconds, lambda: (loop.quit(), False)[1])
    loop.run()


advance(300)
control = ui.Gdk.ModifierType.CONTROL_MASK
for key, expected in ((ui.Gdk.KEY_plus, 16), (ui.Gdk.KEY_minus, 15), (ui.Gdk.KEY_minus, 14), (ui.Gdk.KEY_0, 15)):
    assert window.key_pressed(None, key, 0, control)
    assert ui.load_settings()["fonte"] == expected
assert window.key_pressed(None, ui.Gdk.KEY_comma, 0, control)
advance(300)
dialog = window.preferences
assert window.get_visible_dialog() is dialog
assert window.entry.get_key_capture_widget() is None
assert not window.key_pressed(None, ui.Gdk.KEY_Escape, 0, ui.Gdk.ModifierType(0)), "Esc fechou o app"
dialog.rows["tema"].set_selected(list(ui.THEMES).index("escuro"))
assert manager.get_color_scheme() == ui.Adw.ColorScheme.FORCE_DARK
dialog.rows["fonte"].set_value(20)
dialog.rows["atalhos"].set_active(False)
assert not window.hints.get_visible()
saved = ui.load_settings()
assert (saved["tema"], saved["fonte"], saved["atalhos"]) == ("escuro", 20, False)
dialog.restore()
assert ui.load_settings() == ui.DEFAULTS
assert manager.get_color_scheme() == ui.Adw.ColorScheme.DEFAULT
with patch.object(ui.subprocess, "Popen") as launch:
    window.clear_history()
    launch.assert_called_once_with([ui.BIN, "--activate", "history-clear:"], start_new_session=True)
dialog.force_close()
advance(500)
assert window.preferences is None and window.entry.get_key_capture_widget() is window
window.close()
print("Preferências, temas e diálogo verificados.")

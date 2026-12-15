#!/usr/bin/python3
"""Instala comando de usuário e atalho GNOME sem alterar atalhos existentes."""
import os
from pathlib import Path
import sys
import subprocess
import shutil

import gi
from gi.repository import Gio, GLib

root = Path(__file__).resolve().parent
binary = root / "target/release/rudra-rs"
link = Path.home() / ".local/bin/emaus"
if not binary.is_file():
    sys.exit("Compile antes: cargo build --release")
if os.path.lexists(link) and (not link.is_symlink() or link.resolve() != binary):
    sys.exit(f"Comando já existe e não será substituído: {link}")

schemas = Gio.SettingsSchemaSource.get_default()
shortcut = "<Control>space"
base = "org.gnome.settings-daemon.plugins.media-keys"
custom_schema = base + ".custom-keybinding"
path = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/rudra-rs/"
settings = Gio.Settings.new(base)
paths = settings.get_strv("custom-keybindings")

def conflict(value):
    if isinstance(value, str):
        normalized = value.lower().replace("<primary>", "<control>").replace(" ", "")
        return normalized in ("<control>space", "control+space", "ctrl+space")
    if isinstance(value, (tuple, list)):
        return any(conflict(item) for item in value)
    return False

for schema_id in ("org.gnome.desktop.wm.keybindings", base,
                  "org.gnome.shell.keybindings"):
    schema = schemas.lookup(schema_id, True)
    if schema is None:
        continue
    instance = Gio.Settings.new(schema_id)
    for key in schema.list_keys():
        if conflict(instance.get_value(key).unpack()):
            sys.exit(f"Ctrl+Espaço já está em uso: {schema_id} {key}")
for existing in paths:
    if existing == path:
        continue
    item = Gio.Settings.new_with_path(custom_schema, existing)
    if conflict(item.get_string("binding")):
        sys.exit(f"Ctrl+Espaço já está em uso: {item.get_string('name')}")

ibus_schema = "org.freedesktop.ibus.general.hotkey"
ibus = Gio.Settings.new(ibus_schema) if schemas.lookup(ibus_schema, True) else None
ibus_triggers = ibus.get_strv("trigger") if ibus else []
link.parent.mkdir(parents=True, exist_ok=True)
if not os.path.lexists(link):
    link.symlink_to(binary)
if ibus and any(conflict(trigger) for trigger in ibus_triggers):
    ibus.set_strv("trigger", [trigger for trigger in ibus_triggers if not conflict(trigger)])
    print("Ctrl+Espaço removido dos atalhos de troca de método de entrada do IBus.")
item = Gio.Settings.new_with_path(custom_schema, path)
item.set_string("name", "Emaús")
item.set_string("command", GLib.shell_quote(str(link)))
item.set_string("binding", shortcut)
if path not in paths:
    settings.set_strv("custom-keybindings", paths + [path])
Gio.Settings.sync()
if item.get_string("binding") != shortcut or path not in settings.get_strv("custom-keybindings"):
    sys.exit("Não foi possível gravar o atalho GNOME.")
print(f"Comando: {link}\nAtalho: Ctrl+Espaço")

# Standard desktop entry and themed icon for launchers and window switchers.
data_dir = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
icon = data_dir / "icons/hicolor/scalable/apps/io.github.emaus.Launcher.svg"
desktop = data_dir / "applications/io.github.emaus.Launcher.desktop"
icon.parent.mkdir(parents=True, exist_ok=True)
desktop.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(root / "assets/io.github.emaus.Launcher.svg", icon)
exec_path = str(link).replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
desktop.write_text(
    '[Desktop Entry]\nType=Application\nName=Emaús\n'
    'Comment=Lançador de aplicativos e Bíblia\n'
    f'Exec="{exec_path}"\nIcon=io.github.emaus.Launcher\n'
    'Terminal=false\nCategories=Utility;\n', encoding="utf-8")
print(f"Ícone e lançador desktop: {desktop}")
bible_desktop = data_dir / "applications/io.github.emaus.Biblia.desktop"
bible_desktop.write_text(
    '[Desktop Entry]\nType=Application\nName=Bíblia Emaús\n'
    'Comment=Leitor da Bíblia NVI\n'
    f'Exec="{exec_path}" --bible\nIcon=io.github.emaus.Launcher\n'
    'Terminal=false\nNoDisplay=true\nCategories=Utility;\n', encoding="utf-8")


# User timer runs in the graphical user's session, even when the launcher is closed.
unit_dir = Path.home() / ".config/systemd/user"
unit_dir.mkdir(parents=True, exist_ok=True)
unit_binary = str(binary).replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')
(unit_dir / "emaus-versiculo.service").write_text(
    '[Unit]\nDescription=Emaús: versículo diário\n\n[Service]\nType=oneshot\n'
    f'ExecStart="{unit_binary}" --notify-verse\n', encoding="utf-8")
(unit_dir / "emaus-versiculo.timer").write_text(
    '[Unit]\nDescription=Emaús: versículo diário às 10:30\n\n[Timer]\n'
    'OnCalendar=*-*-* 10:30:00\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n', encoding="utf-8")
try:
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "emaus-versiculo.timer"], check=True)
    print("Notificação diária agendada para 10:30.")
except (OSError, subprocess.CalledProcessError):
    sys.exit("Instalação parcial: não foi possível ativar o timer systemd do usuário.")

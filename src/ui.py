import os
import subprocess
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

BIN = sys.argv[1]
APP_ID = "io.github.emaus.Launcher"
CSS = """
.launcher-shell { border-radius: 16px; background: var(--window-bg-color); color: var(--window-fg-color); }
.search-area { padding: 14px 14px 10px 18px; }
.search-box { min-height: 48px; border-radius: 12px; }
.filters { padding: 0 18px 12px; }
.filter { border-radius: 999px; padding: 3px 13px; min-height: 24px; font-weight: 600; }
.filter:checked { background: var(--accent-bg-color); color: var(--accent-fg-color); }
.results-area { padding: 0 12px; }
.results-list { background: transparent; }
.results-list row { border-radius: 12px; margin: 1px 0; }
.results-list row:hover { background: alpha(currentColor, 0.06); }
.results-list row:selected { background: color-mix(in srgb, var(--accent-bg-color) 26%, transparent); color: inherit; }
.section { padding: 12px 12px 4px; font-weight: 700; opacity: 0.75; }
.result-title { font-weight: 600; }
.empty-state { padding: 56px 24px; }
.empty-title { font-weight: 600; }
.keycap { font-weight: 600; padding: 1px 6px; border-radius: 6px; background: alpha(currentColor, 0.09); }
.footer { padding: 9px 18px 11px; }
.brand { font-weight: 700; }
"""


def launcher_css(settings):
    """Every text size follows the size chosen for result titles."""
    base = settings["fonte"]
    sizes = {
        ".search-box": base + 3, ".filter": base - 2, ".section": base - 3,
        ".result-title": base, ".result-subtitle": base - 3, ".empty-title": base + 1,
        ".empty-hint": base - 1, ".keycap": base - 4, ".footer": base - 3, ".brand": base - 2,
    }
    css = CSS + "".join(f"{name} {{ font-size: {max(9, size)}px; }}\n" for name, size in sizes.items())
    padding = 3 if settings["densidade"] == "compacta" else 8
    return css + f".result-content {{ padding: {padding}px 12px; }}\n"


# Label and the search prefix each filter writes in the search field.
FILTERS = (
    ("Tudo", ""),
    ("Apps", "app: "),
    ("Arquivos", "arq: "),
    ("Pastas", "dir: "),
    ("Web", "web: "),
    ("Sistema", "sis: "),
    ("Comandos", "help: "),
)
HOME = os.path.expanduser("~")


def split_filter(text):
    """Return the index of the active filter and the text without its prefix."""
    prefix, colon, rest = text.partition(":")
    if colon:
        for index, (_, value) in enumerate(FILTERS):
            if value and value.rstrip(": ") == prefix.strip().lower():
                return index, rest.strip()
    return 0, text.strip()


def section_for(action, subtitle=""):
    if action.startswith("app:"):
        return "Mais usados" if subtitle == "Mais usado" else "Aplicativos"
    if action.startswith("appimage:"):
        return "AppImages"
    if action.startswith("open:/"):
        path = action[len("open:"):]
        return "Arquivos e pastas" if path.startswith(HOME + "/") else "Arquivos do sistema"
    if action.startswith("open:"):
        return "Web"
    if action.startswith("query:"):
        return "Comandos"
    if action.startswith("sys:"):
        return "Sistema"
    if action.startswith("copy:"):
        return "Calculadora"
    if action.startswith(("verse", "bible:")):
        return "Bíblia"
    if action == "settings:":
        return "Preferências"
    return "Ações"


def local_path(action):
    """Path of a result stored in the file system, or None."""
    for prefix in ("open:/", "appimage:/"):
        if action.startswith(prefix):
            return action[len(prefix) - 1:]
    return None


def short_path(path):
    return "~" + path[len(HOME):] if path.startswith(HOME + "/") else path


def display_text(text, remove_hyphens=False):
    if remove_hyphens:
        text = text.replace('-', ' ')
    return ' '.join(word.capitalize() if len(word) > 1 and word.isupper() else word for word in text.split())


class Launcher(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Emaús")
        self.app = app
        self.settings = app.settings
        _, width, height = SIZES[self.settings["janela"]]
        self.set_default_size(width, height)
        self.set_decorated(False)
        self.generation = 0
        self.timer = None
        self.process = None
        self.list_size = 0
        self.preferences = None
        self.connect("close-request", self.close_request)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.add_css_class("launcher-shell")
        self.set_content(root)
        search_area = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_area.add_css_class("search-area")
        # The window has no title bar, so empty areas of the header move it.
        handle = Gtk.WindowHandle(child=search_area)
        root.append(handle)

        self.entry = Gtk.SearchEntry()
        self.entry.add_css_class("search-box")
        self.entry.set_hexpand(True)
        self.entry.set_placeholder_text("Aplicativos, arquivos, contas, web…")
        self.entry.set_key_capture_widget(self)
        self.entry.connect("changed", self.changed)
        self.entry.connect("activate", self.activate_selected)
        search_area.append(self.entry)

        gear = Gtk.Button.new_from_icon_name("emblem-system-symbolic")
        gear.add_css_class("flat")
        gear.add_css_class("circular")
        gear.set_valign(Gtk.Align.CENTER)
        gear.set_tooltip_text("Preferências (Ctrl+,)")
        gear.connect("clicked", lambda _button: self.show_preferences())
        search_area.append(gear)

        close = Gtk.Button.new_from_icon_name("window-close-symbolic")
        close.add_css_class("flat")
        close.add_css_class("circular")
        close.set_valign(Gtk.Align.CENTER)
        close.set_tooltip_text("Fechar (Esc)")
        close.connect("clicked", lambda _button: self.close())
        search_area.append(close)

        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        filters.add_css_class("filters")
        self.filters = []
        for label, prefix in FILTERS:
            chip = Gtk.ToggleButton(label=label)
            chip.add_css_class("flat")
            chip.add_css_class("filter")
            chip.set_focus_on_click(False)
            if self.filters:
                chip.set_group(self.filters[0])
            chip.connect("clicked", self.filter_clicked, prefix)
            filters.append(chip)
            self.filters.append(chip)
        self.filters[0].set_active(True)
        root.append(filters)
        root.append(Gtk.Separator())

        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add_css_class("results-area")
        root.append(scroll)
        self.scroll = scroll
        self.list = Gtk.ListBox()
        self.list.add_css_class("results-list")
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.set_activate_on_single_click(True)
        self.list.connect("row-activated", self.activate_row)
        scroll.set_child(self.list)
        self.list.set_header_func(self.update_header)
        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, halign=Gtk.Align.CENTER)
        empty.add_css_class("empty-state")
        self.empty_icon = Gtk.Image.new_from_icon_name("system-search-symbolic")
        self.empty_icon.set_pixel_size(48)
        self.empty_icon.add_css_class("dim-label")
        empty.append(self.empty_icon)
        self.placeholder = Gtk.Label(label="Buscando…")
        self.placeholder.add_css_class("empty-title")
        empty.append(self.placeholder)
        self.empty_hint = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.empty_hint.add_css_class("dim-label")
        self.empty_hint.add_css_class("empty-hint")
        empty.append(self.empty_hint)
        # Keep a Python reference: the list only borrows its placeholder.
        self.empty = empty
        self.list.set_placeholder(empty)

        root.append(Gtk.Separator())
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.add_css_class("footer")
        brand_icon = Gtk.Image.new_from_icon_name(APP_ID)
        brand_icon.set_pixel_size(20)
        footer.append(brand_icon)
        brand = Gtk.Label(label="Emaús")
        brand.add_css_class("brand")
        footer.append(brand)
        self.count = Gtk.Label(xalign=0, hexpand=True)
        self.count.add_css_class("dim-label")
        footer.append(self.count)
        self.hints = Gtk.Box(spacing=8)
        self.path_hints = Gtk.Box(spacing=8)
        for key, text in (("Ctrl+↵", "Mostrar na pasta"), ("Ctrl+Shift+C", "Copiar caminho")):
            self.add_hint(self.path_hints, key, text)
        self.hints.append(self.path_hints)
        self.add_hint(self.hints, "↵", "Abrir")
        self.add_hint(self.hints, "Esc", "Fechar")
        self.hints.set_visible(self.settings["atalhos"])
        footer.append(self.hints)
        root.append(footer)
        self.list.connect("row-selected", self.selection_changed)
        self.path_hints.set_visible(False)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key_pressed)
        self.add_controller(keys)
        self.set_focus(self.entry)
        # The initial list needs no typing delay.
        self.start_search("", self.generation)

    def show_preferences(self):
        if self.get_visible_dialog():
            return
        dialog = Preferences(self.settings, self.settings_changed, self.clear_history)
        dialog.connect("closed", self.preferences_closed)
        # Typing belongs to the dialog while it is open.
        self.entry.set_key_capture_widget(None)
        self.preferences = dialog
        dialog.present(self)

    def preferences_closed(self, _dialog):
        self.preferences = None
        self.entry.set_key_capture_widget(self)
        self.entry.grab_focus()
        # The search options may have changed.
        self.changed(self.entry)

    def settings_changed(self):
        self.app.appearance.apply(self.settings)
        _, width, height = SIZES[self.settings["janela"]]
        self.set_default_size(width, height)
        self.hints.set_visible(self.settings["atalhos"])
        try:
            save_settings(self.settings)
        except OSError as error:
            self.show_error("Não foi possível salvar as preferências", str(error))

    def clear_history(self):
        try:
            subprocess.Popen([BIN, "--activate", "history-clear:"], start_new_session=True)
        except OSError as error:
            self.show_error("Não foi possível limpar o histórico", str(error))
            return
        self.preferences.add_toast(Adw.Toast(title="Histórico limpo"))

    def show_error(self, heading, body):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("close", "Fechar")
        dialog.present(self)

    def change_font(self, delta):
        size = self.settings["fonte"] + delta if delta else DEFAULTS["fonte"]
        self.settings["fonte"] = max(FONT_MIN, min(FONT_MAX, size))
        self.settings_changed()

    @staticmethod
    def add_hint(box, key, text):
        cap = Gtk.Label(label=key)
        cap.add_css_class("keycap")
        box.append(cap)
        label = Gtk.Label(label=text)
        label.add_css_class("dim-label")
        box.append(label)

    def update_header(self, row, before):
        if before and before.section == row.section:
            row.set_header(None)
            return
        label = Gtk.Label(label=row.section, xalign=0)
        label.add_css_class("section")
        row.set_header(label)

    def selection_changed(self, _list, row):
        self.path_hints.set_visible(bool(row and local_path(row.action)))

    def filter_clicked(self, _chip, prefix):
        _, text = split_filter(self.entry.get_text())
        self.entry.set_text(prefix + text)
        self.entry.set_position(-1)
        self.entry.grab_focus()
        self.sync_filter()

    def sync_filter(self):
        # The search text decides which filter is active.
        index, _ = split_filter(self.entry.get_text())
        self.filters[index].set_active(True)

    def set_empty_state(self, title, hint="", icon="system-search-symbolic"):
        self.placeholder.set_label(title)
        self.empty_hint.set_label(hint)
        self.empty_hint.set_visible(bool(hint))
        self.empty_icon.set_from_icon_name(icon)

    def close_request(self, _window):
        self.generation += 1
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.process and self.process.poll() is None:
            self.process.terminate()
        return False

    def changed(self, entry):
        self.generation += 1
        self.sync_filter()
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.process and self.process.poll() is None:
            self.process.terminate()
        # get_first_child() would also return, and remove, the placeholder.
        while row := self.list.get_row_at_index(0):
            self.list.remove(row)
        self.list_size = 0
        self.count.set_label("")
        self.set_empty_state("Buscando…")
        self.timer = GLib.timeout_add(180, self.start_search, entry.get_text(), self.generation)

    def start_search(self, query, generation):
        self.timer = None
        try:
            process = subprocess.Popen([BIN, "--search", query], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as error:
            self.set_empty_state("Não foi possível buscar", str(error), "dialog-error-symbolic")
            return False
        self.process = process

        def collect():
            # Show each batch as it arrives: applications come before file scans.
            pending = b""
            while chunk := process.stdout.read1(65536):
                pending += chunk
                parts = pending.split(b"\0")
                complete = (len(parts) - 1) // 4 * 4
                if complete:
                    GLib.idle_add(self.show_results, generation, b"\0".join(parts[:complete]) + b"\0")
                    pending = b"\0".join(parts[complete:])
            process.stdout.close()
            process.wait()
            GLib.idle_add(self.search_finished, generation)

        threading.Thread(target=collect, daemon=True).start()
        return False

    def search_finished(self, generation):
        if generation == self.generation:
            index, text = split_filter(self.entry.get_text())
            if index and not text:
                self.set_empty_state("Digite o que você procura", f"Filtro ativo: {FILTERS[index][0]}")
            else:
                self.set_empty_state("Nenhum resultado encontrado", "Confira a grafia ou experimente outro filtro.")
        return False

    def show_results(self, generation, data):
        """Append a batch of results, keeping the current selection."""
        if generation != self.generation:
            return False
        fields = data.decode("utf-8", errors="replace").split("\0")
        for i in range(0, len(fields) - 4, 4):
            title, subtitle, icon, action = fields[i:i + 4]
            row = Gtk.ListBoxRow()
            row.action = action
            row.section = section_for(action, subtitle)
            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            content.add_css_class("result-content")
            if os.path.isabs(icon):
                image = Gtk.Image.new_from_file(icon)
            else:
                image = Gtk.Image.new_from_gicon(Gio.ThemedIcon.new_with_default_fallbacks(icon))
            size = 24 if self.settings["densidade"] == "compacta" else 36
            if icon.endswith("-symbolic"):
                # Monochrome icons look heavier: draw them smaller, same width.
                image.set_pixel_size(size * 2 // 3)
                image.set_size_request(size, size)
            else:
                image.set_pixel_size(size)
            content.append(image)
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
            # File names and paths must be shown exactly as they are.
            is_path = action.startswith("open:/")
            name = Gtk.Label(label=title if is_path else display_text(title, action.startswith(("app:", "appimage:"))), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.add_css_class("result-title")
            labels.append(name)
            detail = Gtk.Label(label=short_path(subtitle) if is_path else display_text(subtitle), xalign=0)
            detail.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            detail.add_css_class("dim-label")
            detail.add_css_class("result-subtitle")
            labels.append(detail)
            content.append(labels)
            position = self.list_size
            if position < 9 and self.settings["atalhos"]:
                cap = Gtk.Label(label=f"Alt+{position + 1}", valign=Gtk.Align.CENTER)
                cap.add_css_class("keycap")
                cap.add_css_class("dim-label")
                content.append(cap)
            reveal = Gtk.Revealer()
            reveal.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
            reveal.set_transition_duration(160 if self.settings["animacoes"] else 0)
            reveal.set_child(content)
            row.set_child(reveal)
            self.list.append(row)
            self.list_size += 1
            GLib.idle_add(reveal.set_reveal_child, True)
        self.count.set_label("1 resultado" if self.list_size == 1 else f"{self.list_size} resultados")
        first = self.list.get_row_at_index(0)
        if first and not self.list.get_selected_row():
            self.list.select_row(first)
        return False

    def key_pressed(self, _controller, keyval, _keycode, modifiers):
        if self.get_visible_dialog():
            return False
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        control = bool(modifiers & Gdk.ModifierType.CONTROL_MASK)
        selected = self.list.get_selected_row()
        path = local_path(selected.action) if selected else None
        if control and keyval == Gdk.KEY_comma:
            self.show_preferences()
            return True
        for keys, delta in (
            ((Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add), 1),
            ((Gdk.KEY_minus, Gdk.KEY_KP_Subtract), -1),
            ((Gdk.KEY_0, Gdk.KEY_KP_0), 0),
        ):
            if control and keyval in keys:
                self.change_font(delta)
                return True
        if control and keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if path:
                self.launch("reveal:" + path)
            return True
        if control and modifiers & Gdk.ModifierType.SHIFT_MASK and keyval in (Gdk.KEY_c, Gdk.KEY_C):
            if path:
                self.launch("copy:" + path)
            return True
        if modifiers & Gdk.ModifierType.ALT_MASK and Gdk.KEY_1 <= keyval <= Gdk.KEY_9:
            row = self.list.get_row_at_index(keyval - Gdk.KEY_1)
            if row:
                self.activate_row(self.list, row)
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_Down) and not (modifiers & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK)):
            current = self.list.get_selected_row()
            index = current.get_index() if current else 0
            target = self.list.get_row_at_index(max(0, index + (1 if keyval == Gdk.KEY_Down else -1)))
            if target:
                self.list.select_row(target)
                # Keep typing in the search field while scrolling to the selection.
                ok, bounds = target.compute_bounds(self.list)
                if ok:
                    adjustment = self.scroll.get_vadjustment()
                    top, bottom = bounds.get_y(), bounds.get_y() + bounds.get_height()
                    if target.get_index() == 0:
                        top = 0  # Include the section title.
                    if top < adjustment.get_value():
                        adjustment.set_value(top)
                    elif bottom > adjustment.get_value() + adjustment.get_page_size():
                        adjustment.set_value(bottom - adjustment.get_page_size())
            self.entry.grab_focus()
            return True
        return False

    def activate_selected(self, _entry):
        row = self.list.get_selected_row()
        if row:
            self.activate_row(self.list, row)

    def activate_row(self, _list, row):
        if row.action == "settings:":
            self.show_preferences()
            return
        if row.action.startswith("query:"):
            self.entry.set_text(row.action[len("query:"):])
            self.entry.set_position(-1)
            self.entry.grab_focus()
            return
        self.launch(row.action)

    def launch(self, action):
        try:
            subprocess.Popen([BIN, "--activate", action], start_new_session=True)
        except OSError as error:
            self.show_error("Não foi possível abrir", str(error))
            return
        self.close()


class Emaus(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.ALLOW_REPLACEMENT | Gio.ApplicationFlags.REPLACE,
        )
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(APP_ID)
        self.settings = load_settings()
        self.appearance = Appearance(launcher_css)
        self.appearance.apply(self.settings)

    def do_activate(self):
        if self.window is None:
            self.window = Launcher(self)
            self.window.connect("destroy", self.window_destroyed)
        self.window.present()

    def window_destroyed(self, _window):
        self.window = None

    def do_shutdown(self):
        if self.window:
            self.window.close_request(self.window)
        Adw.Application.do_shutdown(self)


if __name__ == "__main__":
    sys.exit(Emaus().run([sys.argv[0]]))

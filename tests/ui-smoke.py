"""Exercise focus, result navigation and activation in a graphical session."""
import os
import tempfile
from unittest.mock import patch

config = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = config.name
from support import BINARY, load_interface

ui = load_interface("ui", BINARY)
app = ui.Emaus()
assert app.register(None)
settings = ui.Gtk.Settings.get_default()
previous_animations = settings.get_property("gtk-enable-animations")
settings.set_property("gtk-enable-animations", True)
window = ui.Launcher(app)
window.present()
context = ui.GLib.MainContext.default()
while context.pending():
    context.iteration(False)

def advance(milliseconds):
    loop = ui.GLib.MainLoop()
    ui.GLib.timeout_add(milliseconds, lambda: (loop.quit(), False)[1])
    loop.run()

focus = window.get_focus()
assert focus is window.entry or focus.is_ancestor(window.entry), "Busca não recebeu foco"
assert window.entry.get_key_capture_widget() == window
root_box = window.get_content()
footer = root_box.get_last_child()
assert footer.get_first_child().get_icon_name() == ui.APP_ID
assert footer.get_first_child().get_next_sibling().get_label() == "Emaús"
assert ui.display_text("MEU-APLICATIVO", True) == "Meu Aplicativo"
settings.set_property("gtk-enable-animations", previous_animations)
advance(600)
assert window.list.get_row_at_index(0), "Lista inicial vazia"
window.entry.set_text("app: zzz-inexistente")
assert window.list.get_row_at_index(0) is None
advance(4000)
assert window.empty.get_parent() is window.list, "Placeholder removido da lista"
assert window.filters[1].get_active(), "Filtro não acompanhou o texto"
assert window.placeholder.get_label() == "Nenhum resultado encontrado"
window.close_request(window)
window.show_results(window.generation, b"Um\0App\0application-x-executable\0app:one.desktop\0Dois\0App\0application-x-executable\0app:two.desktop\0")
assert window.list.get_selected_row().get_index() == 0
window.show_results(window.generation, "Três\0/tmp/DIR  A\0folder\0open:/tmp/DIR  A\0".encode())
assert window.list.get_selected_row().get_index() == 0, "Novo lote mudou a seleção"
assert window.list.get_row_at_index(2)
window.key_pressed(None, ui.Gdk.KEY_Down, 0, ui.Gdk.ModifierType(0))
assert window.list.get_selected_row().get_index() == 1
with patch.object(ui.subprocess, "Popen") as launch:
    window.activate_selected(window.entry)
    launch.assert_any_call([ui.BIN, "--activate", "app:two.desktop"], start_new_session=True)
window2 = ui.Launcher(app)
window2.close_request(window2)
window2.show_results(window2.generation, b"arq:\0Pesquisar arquivos\0help-browser\0query:arq: \0")
row = window2.list.get_row_at_index(0)
assert row.get_header().get_label() == "Comandos"
assert window2.count.get_label() == "1 resultado"
assert isinstance(row.get_child(), ui.Gtk.Revealer)
window2.activate_row(window2.list, row)
assert window2.entry.get_text() == "arq: "
window2.filters[2].emit("clicked")
window2.entry.set_text("APP: nota")
assert window2.filters[1].get_active()
window2.filters[3].emit("clicked")
assert window2.entry.get_text() == "dir: nota" and window2.filters[3].get_active()
window2.filters[0].emit("clicked")
assert window2.entry.get_text() == "nota" and window2.filters[0].get_active()
window2.close_request(window2)
window2.show_results(window2.generation, b"a.txt\0/tmp/a.txt\0text-x-generic\0open:/tmp/a.txt\0Dois\0Aplicativo\0x\0app:two.desktop\0")
assert window2.path_hints.get_visible()
assert window2.list.get_row_at_index(0).get_header().get_label() == "Arquivos do sistema"
control, shift, alt = (getattr(ui.Gdk.ModifierType, name + "_MASK") for name in ("CONTROL", "SHIFT", "ALT"))
for key, modifiers, action in (
    (ui.Gdk.KEY_Return, control, "reveal:/tmp/a.txt"),
    (ui.Gdk.KEY_C, control | shift, "copy:/tmp/a.txt"),
    (ui.Gdk.KEY_2, alt, "app:two.desktop"),
):
    with patch.object(ui.subprocess, "Popen") as launch, patch.object(window2, "close"):
        assert window2.key_pressed(None, key, 0, modifiers)
        launch.assert_called_once_with([ui.BIN, "--activate", action], start_new_session=True)
window2.close()
print("Abertura, busca, ajuda e navegação verificadas.")

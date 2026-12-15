import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

ROOT = Path(sys.argv[1])
DATA = Path.home() / '.local/share/emaus'
STATE = DATA / 'leitura.json'
PDFS = {'Antigo Testamento': ROOT / 'AT-NVI-Pt.pdf', 'Novo Testamento': ROOT / 'NT-NVI-Pt.pdf'}


def empty_state():
    return {'favorites': [], 'read': [], 'saved': [], 'last': {}}


def load_state():
    if not STATE.exists():
        return empty_state()
    with STATE.open(encoding='utf-8') as f:
        state = json.load(f)
    if not isinstance(state, dict):
        raise ValueError('formato inválido em leitura.json')
    for key, default in [('favorites', []), ('read', []), ('saved', []), ('last', {})]:
        state.setdefault(key, default)
    return state


def save_state(state):
    DATA.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=DATA, delete=False) as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        name = f.name
    os.replace(name, STATE)


class Reader(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Emaús — Bíblia NVI (PDF de 2005)')
        self.set_icon_name('io.github.emaus.Launcher')
        self.set_default_size(900, 750)
        try:
            self.state = load_state()
        except (OSError, ValueError) as e:
            self.state = None
            self.error(f'Não foi possível carregar os dados de leitura: {e}')
            return
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(root)
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title='Bíblia', subtitle='NVI · 2005'))
        root.append(header)

        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        controls.set_margin_top(12); controls.set_margin_bottom(12)
        controls.set_margin_start(16); controls.set_margin_end(16)
        root.append(controls)
        bar = Gtk.Box(spacing=8)
        controls.append(bar)
        self.book = Gtk.DropDown.new_from_strings(list(PDFS))
        bar.append(self.book)
        self.book.connect('notify::selected', self.changed_book)
        self.page = Gtk.SpinButton.new_with_range(1, 1098, 1)
        self.page.set_tooltip_text('Número da página do PDF')
        bar.append(Gtk.Label(label='Página'))
        bar.append(self.page)
        button = Gtk.Button(label='Abrir'); button.connect('clicked', lambda *_: self.show_page()); bar.append(button)
        for icon, tooltip, delta in [('go-previous-symbolic', 'Página anterior', -1), ('go-next-symbolic', 'Próxima página', 1)]:
            button = Gtk.Button.new_from_icon_name(icon); button.set_tooltip_text(tooltip); button.connect('clicked', self.step, delta); bar.append(button)
        actions = Gtk.Box(spacing=8); controls.append(actions)
        self.favorite = Gtk.ToggleButton(label='Favoritar'); self.favorite.connect('toggled', self.toggle, 'favorites'); actions.append(self.favorite)
        self.read = Gtk.ToggleButton(label='Marcar como lida'); self.read.connect('toggled', self.toggle, 'read'); actions.append(self.read)
        self.select_mode = Gtk.ToggleButton(label='Selecionar texto')
        self.select_mode.connect('toggled', self.change_mode); actions.append(self.select_mode)
        self.save_button = Gtk.Button(label='Salvar seleção'); self.save_button.connect('clicked', self.save_selection); actions.append(self.save_button)
        button = Gtk.Button(label='Favoritos e salvos'); button.connect('clicked', self.show_saved); actions.append(button)
        self.status = Gtk.Label(xalign=0); self.status.add_css_class('dim-label'); controls.append(self.status)
        root.append(Gtk.Separator())
        self.stack = Gtk.Stack(vexpand=True); root.append(self.stack)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.picture = Gtk.Picture(can_shrink=True, halign=Gtk.Align.CENTER)
        self.picture.set_margin_top(20); self.picture.set_margin_bottom(20)
        self.picture.set_margin_start(20); self.picture.set_margin_end(20)
        self.picture.set_size_request(680, -1)
        scroll.set_child(self.picture)
        self.stack.add_named(scroll, 'page')
        text_scroll = Gtk.ScrolledWindow(vexpand=True)
        self.text = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=24, right_margin=24, top_margin=20, bottom_margin=20)
        text_scroll.set_child(self.text)
        self.stack.add_named(text_scroll, 'text')
        self.change_mode(self.select_mode)
        self.loading = False
        last = self.state['last']
        index = list(PDFS).index(last.get('book')) if last.get('book') in PDFS else 0
        self.book.set_selected(index)
        self.page.set_value(last.get('page', 1))
        self.show_page()

    def change_mode(self, button):
        selecting = button.get_active()
        self.stack.set_visible_child_name('text' if selecting else 'page')
        self.save_button.set_sensitive(selecting)

    def error(self, message):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=message)
        dialog.connect('response', lambda d, _: d.destroy()); dialog.present()

    def current(self):
        return list(PDFS)[self.book.get_selected()], self.page.get_value_as_int()

    def persist(self):
        try:
            latest = load_state()
            for key in ('chapter_favorites', 'chapter_read', 'chapter_saved', 'last_chapter', 'reading_font_size'):
                if key in latest: self.state[key] = latest[key]
            save_state(self.state)
        except (OSError, ValueError) as e:
            self.error(f'Não foi possível salvar os dados: {e}')
            return False
        return True

    def changed_book(self, *_):
        self.page.set_range(1, 1098 if self.book.get_selected() == 0 else 273)
        self.page.set_value(1)
        if hasattr(self, 'text'): self.show_page()

    def step(self, _button, delta):
        self.page.set_value(self.page.get_value_as_int() + delta)
        self.show_page()

    def show_page(self):
        book, page = self.current()
        try:
            result = subprocess.run(['pdftotext', '-f', str(page), '-l', str(page), '-raw', str(PDFS[book]), '-'], capture_output=True, check=True, text=True)
            image = subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile', '-scale-to', '1600', '-png', str(PDFS[book])], capture_output=True, check=True)
        except (OSError, subprocess.CalledProcessError) as e:
            self.error(f'Não foi possível ler o PDF: {e}'); return
        self.text.get_buffer().set_text(result.stdout.strip())
        self.picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(image.stdout)))
        self.status.set_text(f'{book} · página {page} · NVI dos PDFs fornecidos (2005)')
        self.loading = True
        key = f'{book}:{page}'
        self.favorite.set_active(key in self.state['favorites'])
        self.read.set_active(key in self.state['read'])
        self.loading = False
        self.state['last'] = {'book': book, 'page': page}
        self.persist()

    def toggle(self, button, field):
        if self.loading: return
        book, page = self.current(); key = f'{book}:{page}'
        items = self.state[field]
        if button.get_active() and key not in items: items.append(key)
        elif not button.get_active() and key in items: items.remove(key)
        self.persist()

    def save_selection(self, *_):
        buffer = self.text.get_buffer()
        bounds = buffer.get_selection_bounds()
        if not bounds:
            self.error('Selecione um trecho do texto antes de salvar.'); return
        text = buffer.get_text(*bounds, False).strip()
        if not text: return
        book, page = self.current()
        self.state['saved'].append({'book': book, 'page': page, 'text': text})
        self.persist()

    def show_saved(self, *_):
        window = Gtk.Window(title='Favoritos e trechos salvos', transient_for=self, modal=True, default_width=650, default_height=500)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6); window.set_child(box)
        scroll = Gtk.ScrolledWindow(vexpand=True); box.append(scroll)
        rows = Gtk.ListBox(); scroll.set_child(rows)
        entries = [('Favorita', *key.rsplit(':', 1), '') for key in self.state['favorites']]
        entries += [('Trecho', item['book'], str(item['page']), item['text']) for item in self.state['saved']]
        if not entries:
            box.append(Gtk.Label(label='Nenhum favorito ou trecho salvo.'))
        for kind, book, page, text in entries:
            row = Gtk.ListBoxRow(); row.data = (kind, book, int(page), text)
            label = Gtk.Label(label=f'{kind} · {book} · página {page}\n{text}', xalign=0, wrap=True, selectable=False)
            label.set_margin_top(8); label.set_margin_bottom(8); label.set_margin_start(8); label.set_margin_end(8)
            row.set_child(label); rows.append(row)
        def activate(_rows, row):
            _, book, page, _ = row.data
            self.book.set_selected(list(PDFS).index(book)); self.page.set_value(page); self.show_page(); window.close()
        rows.connect('row-activated', activate)
        def remove(_button):
            row = rows.get_selected_row()
            if not row: return
            kind, book, page, text = row.data
            if kind == 'Favorita': self.state['favorites'].remove(f'{book}:{page}')
            else:
                self.state['saved'].remove({'book': book, 'page': page, 'text': text})
            self.persist(); rows.remove(row); self.show_page()
        button = Gtk.Button(label='Remover selecionado'); button.connect('clicked', remove); box.append(button)
        window.present()


BOOKS = [
    'GÊNESIS', 'ÊXODO', 'LEVÍTICO', 'NÚMEROS', 'DEUTERONÔMIO', 'JOSUÉ', 'JUÍZES', 'RUTE',
    '1 SAMUEL', '2 SAMUEL', '1 REIS', '2 REIS', '1 CRÔNICAS', '2 CRÔNICAS', 'ESDRAS',
    'NEEMIAS', 'ESTER', 'JÓ', 'SALMOS', 'PROVÉRBIOS', 'ECLESIASTES', 'CÂNTICO DOS CÂNTICOS',
    'ISAÍAS', 'JEREMIAS', 'LAMENTAÇÕES', 'EZEQUIEL', 'DANIEL', 'OSÉIAS', 'JOEL', 'AMÓS',
    'OBADIAS', 'JONAS', 'MIQUÉIAS', 'NAUM', 'HABACUQUE', 'SOFONIAS', 'AGEU', 'ZACARIAS', 'MALAQUIAS',
    'MATEUS', 'MARCOS', 'LUCAS', 'JOÃO', 'ATOS DOS APÓSTOLOS', 'ROMANOS', '1 CORÍNTIOS',
    '2 CORÍNTIOS', 'GÁLATAS', 'EFÉSIOS', 'FILIPENSES', 'COLOSSENSES', '1 TESSALONICENSES',
    '2 TESSALONICENSES', '1 TIMÓTEO', '2 TIMÓTEO', 'TITO', 'FILEMOM', 'HEBREUS', 'TIAGO',
    '1 PEDRO', '2 PEDRO', '1 JOÃO', '2 JOÃO', '3 JOÃO', 'JUDAS', 'APOCALIPSE']


def book_label(name):
    return name.title().replace(' Dos ', ' dos ').replace(' Das ', ' das ')


def load_chapters():
    """Index only the supplied PDFs; leave their original page reader available."""
    result = {}
    for testament, names in [(list(PDFS)[0], BOOKS[:39]), (list(PDFS)[1], BOOKS[39:])]:
        raw = subprocess.run(['pdftotext', '-raw', str(PDFS[testament]), '-'],
                             capture_output=True, check=True, text=True).stdout
        positions = []
        for name in names:
            match = re.search(r'(?:\A|\f)' + re.escape(name) + r'\n', raw)
            if not match:
                raise ValueError(f'Livro não encontrado no PDF: {name}')
            positions.append((match.start(), match.end()))
        for index, name in enumerate(names):
            text = raw[positions[index][1]:positions[index + 1][0] if index + 1 < len(names) else len(raw)]
            pages = []
            for page in text.split('\f'):
                # Footnotes begin with a letter and a chapter.verse reference.
                page = re.split(r'(?m)^\s*[a-z]\s*\n\d+\.\d', page, maxsplit=1)[0]
                page = re.sub(r'\n\d+[ \t]*$', '', page)
                pages.append(page)
            text = '\n'.join(pages)
            marker = r'(?m)^(?:Capítulo|Salmo)\s+(\d+)\s*$'
            matches = list(re.finditer(marker, text))
            chapters = {}
            if not matches:
                chapters[1] = text
            else:
                for i, match in enumerate(matches):
                    number = int(match.group(1))
                    chapters[number] = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            result[name] = chapters
    return result


def parse_verses(text, preserve_lines=False):
    # In these PDFs verse numbers precede a line break, including mid-paragraph.
    matches = list(re.finditer(r'(?<!\S)(\d{1,3})[ \t]*(?:[a-z])?[ \t]*\n', text))
    verses = []
    expected = 1
    start = None
    heading = ''
    for match in matches:
        number = int(match.group(1))
        if number != expected:
            continue
        if start is None:
            heading = text[:match.start()].strip()
        else:
            verses.append((expected - 1, text[start:match.start()]))
        start = match.end()
        expected += 1
    if start is not None:
        verses.append((expected - 1, text[start:]))
    def clean(value):
        value = re.sub(r'(?m)^\s*[a-z]\s*$', '', value)
        if preserve_lines:
            return '\n'.join(' '.join(line.split()) for line in value.splitlines() if line.strip())
        return ' '.join(value.split())
    return ' '.join(heading.split()), [(number, clean(value)) for number, value in verses]


class ReadingControls:
    """Shared reading typography and navigation for chapters and verses."""
    def load_reading_state(self):
        # Saving reloads the file first, so an unreadable one is never overwritten.
        try:
            return load_state()
        except (OSError, ValueError) as error:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=f'Não foi possível carregar os dados de leitura: {error}')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present()
            return empty_state()

    def setup_reading(self, header, buffer):
        self.reading_buffer = buffer
        buffer.create_tag('title', size_points=20, weight=Pango.Weight.BOLD, foreground=accent_hex(load_settings()), pixels_below_lines=20)
        buffer.create_tag('heading', family='serif', size_points=19, pixels_below_lines=18)
        buffer.create_tag('number', family='serif', size_points=10, foreground=accent_hex(load_settings()), rise=5000)
        buffer.create_tag('verse', family='serif', size_points=17, pixels_below_lines=16)
        self.font_size = max(12, min(28, int(self.state.get('reading_font_size', 17))))
        self.apply_font_size()
        back = Gtk.Button(label='Voltar ao Emaús')
        back.set_tooltip_text('Voltar ao Emaús')
        back.connect('clicked', self.return_to_launcher)
        header.pack_start(back)
        smaller = Gtk.Button(label='A−'); smaller.set_tooltip_text('Diminuir fonte')
        smaller.connect('clicked', self.change_font, -1); header.pack_end(smaller)
        larger = Gtk.Button(label='A+'); larger.set_tooltip_text('Aumentar fonte')
        larger.connect('clicked', self.change_font, 1); header.pack_end(larger)

    def apply_font_size(self):
        tags = self.reading_buffer.get_tag_table()
        for name, size in [('title', self.font_size + 3), ('heading', self.font_size + 2),
                           ('number', max(8, self.font_size - 7)), ('verse', self.font_size)]:
            tags.lookup(name).set_property('size-points', size)

    def change_font(self, _button, delta):
        self.font_size = max(12, min(28, self.font_size + delta))
        self.apply_font_size()
        self.state['reading_font_size'] = self.font_size
        try:
            latest = load_state()
            latest['reading_font_size'] = self.font_size
            save_state(latest)
        except (OSError, ValueError) as error:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=f'Não foi possível salvar o tamanho da fonte: {error}')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present()

    def return_to_launcher(self, *_):
        executable = os.environ.get('EMAUS_EXECUTABLE', str(ROOT / 'target/release/rudra-rs'))
        try:
            subprocess.Popen([executable], start_new_session=True)
        except OSError as error:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=f'Não foi possível abrir o Emaús: {error}')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present()
            return
        self.close()


def find_chapter(reference):
    """Book and chapter of a reference such as 'Gênesis 1:1', or None."""
    match = re.fullmatch(r'\s*(.+?)\s+(\d+)(?::\d+(?:-\d+)?)?\s*', reference or '')
    if not match:
        return None
    book = ' '.join(match.group(1).split()).casefold()
    for name in BOOKS:
        if book in (name.casefold(), book_label(name).casefold()):
            return name, int(match.group(2))
    return None


class ChapterReader(ReadingControls, Adw.ApplicationWindow):
    def __init__(self, app, reference=None):
        super().__init__(application=app, title='Bíblia Emaús')
        self.set_icon_name('io.github.emaus.Launcher')
        self.set_default_size(1100, 800)
        self.state = self.load_reading_state()
        for key in ('chapter_favorites', 'chapter_read', 'chapter_saved'):
            self.state.setdefault(key, [])
        self.loading = True
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(root)
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title='Bíblia', subtitle='NVI · 2005'))
        root.append(header)
        original = Gtk.Button(label='Páginas do PDF')
        original.set_tooltip_text('Abrir páginas originais e favoritos anteriores')
        original.connect('clicked', lambda *_: Reader(app).present())
        header.pack_end(original)
        bar = Gtk.Box(spacing=8)
        bar.set_margin_top(12); bar.set_margin_bottom(12); bar.set_margin_start(18); bar.set_margin_end(18)
        root.append(bar)
        self.book = Gtk.DropDown.new_from_strings([book_label(name) for name in BOOKS])
        bar.append(self.book)
        self.book.connect('notify::selected', self.book_changed)
        previous = Gtk.Button.new_from_icon_name('go-previous-symbolic'); previous.set_tooltip_text('Capítulo anterior')
        previous.connect('clicked', self.step, -1); bar.append(previous)
        following = Gtk.Button.new_from_icon_name('go-next-symbolic'); following.set_tooltip_text('Próximo capítulo')
        following.connect('clicked', self.step, 1); bar.append(following)
        self.favorite = Gtk.ToggleButton(label='Favoritar'); self.favorite.connect('toggled', self.toggle, 'chapter_favorites'); bar.append(self.favorite)
        self.read = Gtk.ToggleButton(label='Marcar como lido'); self.read.connect('toggled', self.toggle, 'chapter_read'); bar.append(self.read)
        save = Gtk.Button(label='Salvar seleção'); save.connect('clicked', self.save_selection); bar.append(save)
        saved = Gtk.Button(label='Favoritos e salvos'); saved.connect('clicked', self.show_saved); bar.append(saved)
        root.append(Gtk.Separator())
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, vexpand=True)
        root.append(body)
        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body.append(scroll)
        self.text = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD, cursor_visible=False)
        self.text.set_left_margin(36); self.text.set_right_margin(36); self.text.set_top_margin(28); self.text.set_bottom_margin(40)
        self.text.set_pixels_below_lines(5)
        self.buffer = self.text.get_buffer()
        self.setup_reading(header, self.buffer)
        scroll.set_child(self.text)
        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        side.set_size_request(270, -1)
        side.set_margin_top(22); side.set_margin_start(18); side.set_margin_end(18)
        body.append(side)
        self.side_title = Gtk.Label(xalign=0); self.side_title.add_css_class('title-3'); side.append(self.side_title)
        note = Gtk.Label(label='Capítulos', xalign=0); note.add_css_class('dim-label'); side.append(note)
        side_scroll = Gtk.ScrolledWindow(vexpand=True); side.append(side_scroll)
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=5, min_children_per_line=5, row_spacing=4, column_spacing=4)
        side_scroll.set_child(self.grid)
        try:
            self.chapters = load_chapters()
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=f'Não foi possível carregar os capítulos: {error}')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present()
            bar.set_sensitive(False)
            return
        last = self.state.get('last_chapter', {})
        name = last.get('book', 'GÊNESIS')
        self.current_chapter = last.get('chapter', 1)
        target = find_chapter(reference)
        if target:
            name, self.current_chapter = target
        self.book.set_selected(BOOKS.index(name) if name in BOOKS else 0)
        self.loading = False
        self.show_chapter()

    def persist(self):
        try:
            latest = load_state()
            for key in ('favorites', 'read', 'saved', 'last', 'reading_font_size'):
                if key in latest: self.state[key] = latest[key]
            save_state(self.state)
        except (OSError, ValueError) as error:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=f'Não foi possível salvar: {error}')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present()

    def book_changed(self, *_):
        if self.loading: return
        self.current_chapter = 1
        self.show_chapter()

    def step(self, _button, delta):
        name = BOOKS[self.book.get_selected()]
        if self.current_chapter + delta in self.chapters[name]:
            self.current_chapter += delta
            self.show_chapter()

    def open_chapter(self, _button, number):
        self.current_chapter = number
        self.show_chapter()

    def show_chapter(self):
        name = BOOKS[self.book.get_selected()]
        chapters = self.chapters[name]
        if self.current_chapter not in chapters: self.current_chapter = min(chapters)
        number = self.current_chapter
        label = book_label(name)
        raw_chapter = chapters[number]
        heading, verses = parse_verses(raw_chapter, name == 'SALMOS')
        numbers = [int(value) for value in re.findall(r'(?<!\S)(\d{1,3})[ \t]*(?:[a-z])?[ \t]*\n', raw_chapter)]
        uncertain = not verses or any(len(verses) + 2 < value < 200 for value in numbers)
        self.buffer.set_text('')
        def add(value, tag):
            self.buffer.insert_with_tags_by_name(self.buffer.get_end_iter(), value, tag)
        add(f'{label} {number}\n', 'title')
        if uncertain:
            add('A extração deste capítulo pode estar incompleta. Consulte Páginas do PDF para conferir o texto original.\n\n', 'heading')
        if heading: add(heading + '\n\n', 'heading')
        if verses:
            for verse, text in verses:
                add(str(verse) + ' ', 'number')
                add(text + '\n\n', 'verse')
        else:
            add(chapters[number].strip(), 'verse')
        self.text.scroll_to_iter(self.buffer.get_start_iter(), 0, False, 0, 0)
        self.side_title.set_text(label)
        while child := self.grid.get_first_child(): self.grid.remove(child)
        for n in sorted(chapters):
            button = Gtk.Button(label=str(n))
            button.add_css_class('suggested-action' if n == number else 'flat')
            button.connect('clicked', self.open_chapter, n)
            self.grid.append(button)
        self.loading = True
        key = f'{name}:{number}'
        self.favorite.set_active(key in self.state['chapter_favorites'])
        self.read.set_active(key in self.state['chapter_read'])
        self.loading = False
        self.state['last_chapter'] = {'book': name, 'chapter': number}
        self.persist()

    def toggle(self, button, field):
        if self.loading: return
        key = f'{BOOKS[self.book.get_selected()]}:{self.current_chapter}'
        items = self.state[field]
        if button.get_active() and key not in items: items.append(key)
        elif not button.get_active() and key in items: items.remove(key)
        self.persist()

    def save_selection(self, *_):
        bounds = self.buffer.get_selection_bounds()
        if not bounds:
            dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE, text='Selecione um trecho para salvar.')
            dialog.connect('response', lambda d, _: d.destroy()); dialog.present(); return
        text = self.buffer.get_text(*bounds, False).strip()
        if text:
            self.state['chapter_saved'].append({'book': BOOKS[self.book.get_selected()], 'chapter': self.current_chapter, 'text': text})
            self.persist()

    def show_saved(self, *_):
        window = Gtk.Window(title='Favoritos e trechos salvos', transient_for=self, modal=True, default_width=600, default_height=500)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8); window.set_child(box)
        scroll = Gtk.ScrolledWindow(vexpand=True); box.append(scroll)
        rows = Gtk.ListBox(); scroll.set_child(rows)
        entries = [('Favorito', *key.rsplit(':', 1), '') for key in self.state['chapter_favorites']]
        entries += [('Trecho', item['book'], str(item['chapter']), item['text']) for item in self.state['chapter_saved']]
        for kind, book, chapter, text in entries:
            row = Gtk.ListBoxRow(); row.data = (kind, book, int(chapter), text)
            label = Gtk.Label(label=f'{kind} · {book_label(book)} {chapter}\n{text}', xalign=0, wrap=True)
            label.set_margin_top(10); label.set_margin_bottom(10); label.set_margin_start(12); label.set_margin_end(12)
            row.set_child(label); rows.append(row)
        def activate(_rows, row):
            _, book, chapter, _ = row.data
            self.loading = True; self.book.set_selected(BOOKS.index(book)); self.loading = False
            self.current_chapter = chapter; self.show_chapter(); window.close()
        rows.connect('row-activated', activate)
        def remove(_button):
            row = rows.get_selected_row()
            if not row: return
            kind, book, chapter, text = row.data
            if kind == 'Favorito': self.state['chapter_favorites'].remove(f'{book}:{chapter}')
            else: self.state['chapter_saved'].remove({'book': book, 'chapter': chapter, 'text': text})
            self.persist(); rows.remove(row); self.show_chapter()
        button = Gtk.Button(label='Remover selecionado'); button.connect('clicked', remove); box.append(button)
        window.present()


class VerseReader(ReadingControls, Adw.ApplicationWindow):
    def __init__(self, app, title, text):
        super().__init__(application=app, title='Emaús')
        self.set_icon_name('io.github.emaus.Launcher')
        self.set_default_size(800, 500)
        self.state = self.load_reading_state()
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(root)
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title='Versículo', subtitle='Emaús'))
        root.append(header)
        root.append(Gtk.Separator())
        scroll = Gtk.ScrolledWindow(vexpand=True)
        root.append(scroll)
        self.text = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD, cursor_visible=False)
        self.text.set_left_margin(36); self.text.set_right_margin(36)
        self.text.set_top_margin(32); self.text.set_bottom_margin(36)
        self.text.set_pixels_below_lines(5)
        self.buffer = self.text.get_buffer()
        self.setup_reading(header, self.buffer)
        self.buffer.insert_with_tags_by_name(self.buffer.get_end_iter(), title + '\n\n', 'title')
        self.buffer.insert_with_tags_by_name(self.buffer.get_end_iter(), text, 'verse')
        scroll.set_child(self.text)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id='io.github.emaus.Biblia', flags=Gio.ApplicationFlags.NON_UNIQUE)
    def do_startup(self):
        Adw.Application.do_startup(self)
        Appearance().apply(load_settings())

    def do_activate(self):
        if len(sys.argv) > 4 and sys.argv[2] == '--verse':
            win = VerseReader(self, sys.argv[3], sys.argv[4])
        elif len(sys.argv) > 3 and sys.argv[2] == '--chapter':
            win = ChapterReader(self, sys.argv[3])
        else:
            win = ChapterReader(self)
        win.present()

if __name__ == '__main__':
    sys.exit(App().run([sys.argv[0]]))

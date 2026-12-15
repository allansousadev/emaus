"""Exercise PDF reading and persistence without touching the user's data."""
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from support import load_interface

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory:
    os.environ['HOME'] = directory
    os.environ.pop('XDG_CONFIG_HOME', None)
    ui = load_interface('bible_ui', root)
    app = ui.App()
    assert app.register(None)
    window = ui.Reader(app)
    buffer = window.text.get_buffer()
    assert 'GÊNESIS' in buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
    assert window.stack.get_visible_child_name() == 'page'
    assert window.picture.get_paintable() is not None
    window.select_mode.set_active(True)
    assert window.stack.get_visible_child_name() == 'text'
    window.favorite.set_active(True)
    window.read.set_active(True)
    buffer.select_range(buffer.get_start_iter(), buffer.get_iter_at_offset(7))
    window.save_selection()
    state = ui.load_state()
    assert state['favorites'] == ['Antigo Testamento:1']
    assert state['read'] == ['Antigo Testamento:1']
    assert state['saved'][0]['text'] == 'GÊNESIS'
    window.book.set_selected(1)
    assert 'MATEUS' in buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
    window.close()
    chapter = ui.ChapterReader(app)
    assert len(chapter.chapters) == 66
    assert sum(map(len, chapter.chapters.values())) == 1189
    heading, verses = ui.parse_verses(chapter.chapters['GÊNESIS'][1])
    assert len(verses) == 31 and verses[0][1].startswith('No princípio Deus criou')
    assert len(ui.parse_verses(chapter.chapters['MATEUS'][1])[1]) == 25
    assert len(ui.parse_verses(chapter.chapters['SALMOS'][104], True)[1]) == 35
    chapter.book.set_selected(ui.BOOKS.index('SALMOS'))
    chapter.open_chapter(None, 104)
    text = chapter.buffer.get_text(chapter.buffer.get_start_iter(), chapter.buffer.get_end_iter(), False)
    assert 'Salmos 104' in text and 'Bendiga' in text
    chapter.favorite.set_active(True)
    assert 'SALMOS:104' in ui.load_state()['chapter_favorites']
    chapter.change_font(None, 1)
    assert ui.load_state()['reading_font_size'] == 18
    assert chapter.buffer.get_tag_table().lookup('verse').get_property('size-points') == 18
    verse = ui.VerseReader(app, 'Versículo do dia: Gênesis 1:1', 'No princípio Deus criou os céus e a terra.')
    assert verse.font_size == 18
    assert verse.buffer.get_tag_table().lookup('verse').get_property('size-points') == 18
    verse.change_font(None, -1)
    assert ui.load_state()['reading_font_size'] == 17
    with patch.object(ui.subprocess, 'Popen') as launch:
        verse.return_to_launcher()
        launch.assert_called_once()
    chapter.close()
    assert ui.find_chapter('Gênesis 2:8') == ('GÊNESIS', 2)
    assert ui.find_chapter('1 Coríntios 13:4') == ('1 CORÍNTIOS', 13)
    assert ui.find_chapter('Livro inexistente 1:1') is None
    opened = ui.ChapterReader(app, 'Salmos 23:1')
    text = opened.buffer.get_text(opened.buffer.get_start_iter(), opened.buffer.get_end_iter(), False)
    assert text.startswith('Salmos 23')
    opened.close()
    print('Leitura, fonte, retorno e versículo diário verificados.')

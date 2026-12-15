#!/usr/bin/env python3
"""Cria uma pequena seleção diária conferível a partir dos PDFs locais do usuário."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import os

root = Path(__file__).resolve().parent
try:
    output = subprocess.run(['pdftotext', '-f', '1', '-l', '2', '-raw', str(root / 'AT-NVI-Pt.pdf'), '-'], check=True, capture_output=True, text=True).stdout
    chapters = re.split(r'Capítulo\s+[12]\s*\n', output)
    if len(chapters) < 3:
        raise ValueError('Não foi possível identificar os capítulos de Gênesis.')
    # Only verses with unambiguous delimiters in this particular PDF are used.
    specs = [(1, 1, 2), (1, 2, 3), (1, 3, 4), (1, 13, 14), (1, 19, 20),
             (1, 31, None), (2, 1, 2), (2, 8, 9), (2, 9, 10), (2, 15, 16), (2, 24, 25)]
    verses = []
    for chapter, verse, following in specs:
        text = chapters[chapter]
        match = re.search(r'(?m)^' + str(verse) + r'\s*\n', text)
        if not match: raise ValueError(f'Gênesis {chapter}:{verse} não encontrado.')
        rest = text[match.end():]
        if following:
            end = re.search(r'(?m)(?:^|\s)' + str(following) + r'\s*\n', rest)
            if not end: raise ValueError(f'Fim de Gênesis {chapter}:{verse} não encontrado.')
            rest = rest[:end.start()]
        else:
            rest = re.split(r'(?m)^a\s*\n\d+\.\d', rest)[0]
        rest = re.sub(r'(?m)^\s*[a-z]\s*$', '', rest)
        rest = ' '.join(rest.split())
        if not 5 < len(rest) < 700: raise ValueError(f'Texto inválido: Gênesis {chapter}:{verse}.')
        verses.append((f'Gênesis {chapter}:{verse}', rest))
    target = Path.home() / '.local/share/emaus/biblia.tsv'
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=target.parent, delete=False) as f:
        for reference, text in verses: f.write(f'{reference}\t{text}\n')
        temp = f.name
    os.replace(temp, target)
    print(f'{len(verses)} versículos de Gênesis preparados em {target}.')
except (OSError, ValueError, subprocess.CalledProcessError) as error:
    sys.exit(f'Importação falhou: {error}')

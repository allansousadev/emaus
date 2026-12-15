#!/usr/bin/env python3
"""Importa um JSON bíblico obtido legalmente no formato books/chapters/verses."""
import json
import os
from pathlib import Path
import sys
import tempfile

if len(sys.argv) != 2:
    sys.exit("Uso: python3 importar-biblia.py /caminho/biblia.json")
try:
    with open(sys.argv[1], encoding="utf-8-sig") as source:
        data = json.load(source)
    rows = []
    for book in data["books"]:
        for chapter in book["chapters"]:
            for verse in chapter["verses"]:
                reference = verse.get("name") or f"{book['name']} {chapter['chapter']}:{verse['verse']}"
                text = verse["text"]
                if not isinstance(reference, str) or not isinstance(text, str) or not text.strip():
                    raise ValueError("Referência ou texto inválido")
                rows.append((" ".join(reference.split()), " ".join(text.split())))
    if not rows:
        raise ValueError("Nenhum versículo encontrado")
    target = Path.home() / ".local/share/emaus/biblia.tsv"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as output:
        temporary = Path(output.name)
        for reference, text in rows:
            output.write(f"{reference}\t{text}\n")
    os.replace(temporary, target)
    print(f"Importados {len(rows)} versículos em {target}")
except (OSError, ValueError, KeyError, TypeError) as error:
    sys.exit(f"Não foi possível importar a Bíblia: {error}")

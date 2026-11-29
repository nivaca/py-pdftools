"""Las palabras buscadas (como el vocabulario de KOReader): cada palabra que se busca en la web se guarda con su
oración, el documento y la página, para repasarlas, borrarlas o exportarlas (CSV, o como tarjetas para Anki). Se
guardan en la carpeta de la configuración, en looked-up.json, y nunca salen del equipo."""

from __future__ import annotations

import csv
import datetime
import io
import json
import re

from . import config

FILE = "looked-up.json"
MOST = 2000  # (the oldest go beyond this)


def path():
    return config.config_dir() / FILE


def entries() -> list[dict]:
    """The words looked up, the newest last: {word, sentence, document, page, date}."""
    try:
        found = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in found if isinstance(e, dict) and e.get("word")] if isinstance(found, list) else []


def save(items: list[dict]) -> None:
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(items[-MOST:], ensure_ascii=False, indent=1), encoding="utf-8")


def add(word: str, sentence: str = "", document: str = "", page: int = 0) -> dict:
    """WORD, looked up in SENTENCE of DOCUMENT, at PAGE (1-based), kept; the same word in the same sentence again
    is moved to the end, not kept twice."""
    word = " ".join(word.split())
    entry = {"word": word, "sentence": " ".join(sentence.split()), "document": document, "page": page,
             "date": datetime.date.today().isoformat()}
    items = [e for e in entries() if (e.get("word"), e.get("sentence")) != (entry["word"], entry["sentence"])]
    save(items + [entry])
    return entry


def sentence_around(text: str, word: str) -> str:
    """The sentence of TEXT (a paragraph) that holds WORD; the paragraph itself if it can't be told."""
    parts = re.split(r"(?<=[.;!?·])\s+", " ".join(text.split()))
    for part in parts:
        if word and word in part:
            return part
    return " ".join(text.split())


def to_csv(items: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["word", "sentence", "document", "page", "date"])
    for e in items:
        writer.writerow([e.get("word", ""), e.get("sentence", ""), e.get("document", ""), e.get("page", ""),
                         e.get("date", "")])
    return out.getvalue()


def to_cards(items: list[dict]) -> str:
    """Flash cards, as Anki imports them (a line each, separated by tabs): the word in front; behind, its
    sentence and where it was."""
    lines = []
    for e in items:
        back = e.get("sentence", "")
        where = f"{e.get('document', '')}, p. {e.get('page')}" if e.get("document") else ""
        back = f"{back} ({where})" if where else back
        lines.append(f"{e.get('word', '')}\t{back}".replace("\n", " "))
    return "\n".join(lines) + "\n"

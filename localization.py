"""Local display strings for Voltverk. Never translate project data or calculation keys."""
import csv
from functools import lru_cache
from pathlib import Path
from string import Formatter

LANGUAGES = {"nb": "Norsk bokmål", "en": "English", "sv": "Svenska",
             "da": "Dansk", "de": "Deutsch"}
DIRECTORY = Path(__file__).resolve().parent / "locales"
_language = "nb"


def get_language():
    return _language


def set_language(code):
    global _language
    _language = code if isinstance(code, str) and code in LANGUAGES else "nb"
    return _language


def _fields(phrase):
    names = []
    for _, field, spec, conversion in Formatter().parse(phrase):
        if field is not None:
            if not field.isidentifier() or conversion or spec:
                raise ValueError("Use simple named placeholders like {name}")
            names.append(field)
    return sorted(names)


def read_dictionary(path, code):
    """The same validation runs in the desktop app and in contributor checks."""
    result = {}
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter=";", strict=True)
        if next(rows, []) != ["nb", code]:
            raise ValueError(f"{path.name} requires the header nb;{code}")
        for row in rows:
            if not row:
                continue
            try:
                source, value = row
                if not source.strip() or not value.strip() or source in result:
                    raise ValueError("Missing text or duplicate Norwegian phrase")
                if _fields(source) != _fields(value):
                    raise ValueError("The placeholder names must match")
            except ValueError as exc:
                raise ValueError(f"{path.name} line {rows.line_num}: {exc}") from exc
            result[source] = value
    return result


@lru_cache(maxsize=len(LANGUAGES))
def _dictionary(code):
    if code == "nb":
        return {}
    try:
        return read_dictionary(DIRECTORY / f"{code}.csv", code)
    except (OSError, UnicodeError, csv.Error, ValueError):
        return {}


def tr(source, /, **values):
    phrase = _dictionary(_language).get(source, source)
    if not values:
        return phrase
    try:
        _fields(phrase)
        return phrase.format(**values)
    except (IndexError, KeyError, ValueError):
        return source

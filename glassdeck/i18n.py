"""Interface language. tr("English text") -> the text in the chosen language.

The language is read from the config file when this module is first imported,
so even class-level texts are translated; changing it in Settings restarts
GlassDeck. English text is the key; a text without a translation is shown in
English."""
import json
import locale
import os

LANGUAGES = (   # (code, name in its own language)
    ("auto", None),
    ("en", "English"),
    ("vi", "Tiếng Việt"),
    ("zh", "简体中文"),
    ("ja", "日本語"),
    ("ko", "한국어"),
)
CODES = tuple(c for c, _n in LANGUAGES)


def system_language():
    """Best match for the machine's own language: en, vi, zh, ja or ko."""
    names = []
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var)
        if v:
            names += v.split(":")
    try:
        names.append(locale.getlocale()[0] or "")
    except (ValueError, TypeError):
        pass
    for name in names:
        code = name.lower().replace("-", "_").split("_")[0].split(".")[0]
        if code in ("vi", "zh", "ja", "ko", "en"):
            return code
    return "en"


def _configured():
    path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "glassdeck", "config.json")
    try:
        with open(path) as f:
            value = json.load(f).get("language", "auto")
    except (OSError, ValueError, AttributeError):
        value = "auto"
    return value if value in CODES else "auto"


def resolve(setting):
    return system_language() if setting == "auto" else setting


_lang = "en"
_table = {}


def set_language(setting):
    """setting: 'auto' or a language code."""
    global _lang, _table
    _lang = resolve(setting)
    _table = {}
    if _lang != "en":
        from .i18n_data import DATA
        col = {"vi": 0, "zh": 1, "ja": 2, "ko": 3}[_lang]
        _table = {en: t[col] for en, t in DATA.items() if t[col]}


def language():
    return _lang


def tr(text):
    return _table.get(text, text)


set_language(_configured())

"""Armenian-aware text normalisation shared by the parser and the classifier."""
from __future__ import annotations

import re
import unicodedata

# Legal forms and noise words stripped from vendor names before comparison.
LEGAL_FORMS = {"սպը", "փբը", "բբը", "աձ", "ա/ձ", "ooo", "llc", "cjsc", "ojsc", "ip", "ltd", "ֆ/ա", "ֆա"}

_QUOTES = str.maketrans({c: " " for c in "«»\"'“”„‘’`´"})
_SPACE_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"[0-9]+(?:[.,][0-9]+)?|[^\W\d_]+", re.UNICODE)


def norm(text) -> str:
    """Lower-case, unify Armenian ligatures/variants, drop quotes, collapse spaces.

    - «և» (U+0587) → «եվ», so "առևտուր" and "առեվտուր" match.
    - Armenian full stop/comma/hyphen variants become plain punctuation.
    - Latin and Armenian are both lower-cased (Python handles Armenian case).
    """
    if text is None:
        return ""
    s = str(text).replace("և", "եվ")
    s = unicodedata.normalize("NFKC", s).replace("եւ", "եվ")  # NFKC splits և into ե+ւ
    s = s.replace("։", ".").replace("՝", ",").replace("֊", "-")
    s = s.lower().translate(_QUOTES)
    s = s.replace(" ", " ").replace(" ", " ")
    return _SPACE_RE.sub(" ", s).strip()


def tokens(text) -> list[str]:
    """Word tokens with digits split from letters ("2կգ" → ["2", "կգ"])."""
    return _TOKEN_RE.findall(norm(text))


def vendor_key(text) -> str:
    """Comparable vendor name: normalised, legal forms and punctuation removed."""
    toks = [t for t in tokens(text) if t not in LEGAL_FORMS]
    return " ".join(toks)


def contains_phrase(haystack_norm: str, needle_norm: str) -> bool:
    return bool(needle_norm) and needle_norm in haystack_norm


def has_token(tok_list: list[str], needle: str, prefix: bool = False) -> bool:
    if prefix:
        return any(t.startswith(needle) for t in tok_list)
    return needle in tok_list

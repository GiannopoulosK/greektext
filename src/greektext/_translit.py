"""Greek to Latin transliteration.

The ``elot743`` scheme follows ELOT 743 (2nd edition, type 2 transcription, the same system as
the UN 1987 and ISO 843 transcriptions). Sources and the per-row check are listed in
``docs/transliteration.md``.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Literal, NamedTuple

from ._chars import (
    ACCENTS,
    DELETE_INVISIBLE,
    DIACRITICS,
    DIALYTIKA,
    GREEK_LETTERS,
    SPACING_YPOGEGRAMMENI,
)

__all__ = ["to_latin"]

# --------------------------------------------------------------------------- scheme tables


@dataclass(frozen=True)
class Scheme:
    """A Greek -> Latin transliteration table. Keys are lowercase, unaccented Greek."""

    #: Single letters.
    letters: Mapping[str, str]
    #: Vowel digraphs: αι ει οι ου υι.
    vowel_digraphs: Mapping[str, str]
    #: αυ ευ ηυ -> (form before a vowel or voiced consonant, form before a voiceless consonant
    #: or at the end of the word).
    u_digraphs: Mapping[str, tuple[str, str]]
    #: Consonant digraphs: γγ γκ γξ γχ.
    consonant_digraphs: Mapping[str, str]
    #: Overrides for consonant digraphs at the start of a word.
    initial_digraphs: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    #: μπ -> (at the start or end of a word, inside a word).
    mp: tuple[str, str] = ("b", "mp")


_ELOT743 = Scheme(
    letters=MappingProxyType(
        {
            "α": "a",
            "β": "v",
            "γ": "g",
            "δ": "d",
            "ε": "e",
            "ζ": "z",
            "η": "i",
            "θ": "th",
            "ι": "i",
            "κ": "k",
            "λ": "l",
            "μ": "m",
            "ν": "n",
            "ξ": "x",
            "ο": "o",
            "π": "p",
            "ρ": "r",
            "σ": "s",
            "ς": "s",
            "τ": "t",
            "υ": "y",
            "φ": "f",
            "χ": "ch",
            "ψ": "ps",
            "ω": "o",
        }
    ),
    vowel_digraphs=MappingProxyType({"αι": "ai", "ει": "ei", "οι": "oi", "ου": "ou", "υι": "yi"}),
    u_digraphs=MappingProxyType({"αυ": ("av", "af"), "ευ": ("ev", "ef"), "ηυ": ("iv", "if")}),
    consonant_digraphs=MappingProxyType({"γγ": "ng", "γκ": "gk", "γξ": "nx", "γχ": "nch"}),
)

_SIMPLE = replace(
    _ELOT743,
    letters=MappingProxyType({**_ELOT743.letters, "η": "i", "ι": "i", "υ": "i", "ξ": "ks"}),
    vowel_digraphs=MappingProxyType({**_ELOT743.vowel_digraphs, "ει": "i", "οι": "i", "υι": "i"}),
    u_digraphs=MappingProxyType({**_ELOT743.u_digraphs, "αυ": ("av", "av"), "ευ": ("ev", "ev")}),
    initial_digraphs=MappingProxyType({"γκ": "g"}),
)

#: Used by :func:`greektext.phonetic_key`: ELOT 743 with ξ -> ks and χ -> x (the key's symbol
#: for the χ sound, which Greeklish also writes as "x"), and a nasal γ written as g.
PHONETIC_SCHEME = replace(
    _ELOT743,
    letters=MappingProxyType({**_ELOT743.letters, "ξ": "ks", "χ": "x"}),
    consonant_digraphs=MappingProxyType({**_ELOT743.consonant_digraphs, "γξ": "gks", "γχ": "gx"}),
)

#: The name of a public transliteration scheme.
SchemeName = Literal["elot743", "simple"]

#: The public transliteration schemes by name.
SCHEMES: Mapping[str, Scheme] = MappingProxyType({"elot743": _ELOT743, "simple": _SIMPLE})

#: After αυ / ευ / ηυ, these letters give the v form; anything else (voiceless consonant, end of
#: word) gives the f form.
_VOICED_AFTER_U = frozenset("αεηιοωυβγδζλμνρ")


def _base_letters() -> Mapping[str, str]:
    """Each Greek letter -> its lowercase unaccented base (ϐ -> β, Ά -> α, ἅ -> α ...)."""
    table: dict[str, str] = {}
    for ch in GREEK_LETTERS:
        base = unicodedata.normalize("NFKD", ch)[0].lower()
        table[ch] = base
    return MappingProxyType(table)


_BASE = _base_letters()

# --------------------------------------------------------------------------- Greek -> Latin


class _Letter(NamedTuple):
    base: str  # lowercase, unaccented
    original: str  # NFC of the letter with its marks
    upper: bool
    accent: bool  # stressed (tonos, varia, perispomeni): a digraph cannot start here
    dialytika: bool


def _tokenize(text: str) -> list[_Letter | str]:
    """Split text into Greek letters (with their marks) and runs of anything else."""
    items: list[_Letter | str] = []
    raw: list[str] = []
    decomposed = unicodedata.normalize("NFD", text)
    i, n = 0, len(decomposed)
    while i < n:
        ch = decomposed[i]
        j = i + 1
        while j < n and decomposed[j] in DIACRITICS:
            j += 1
        if ch in GREEK_LETTERS:
            if raw:
                items.append(unicodedata.normalize("NFC", "".join(raw)))
                raw = []
            marks = decomposed[i + 1 : j]
            items.append(
                _Letter(
                    base=_BASE[ch],
                    original=unicodedata.normalize("NFC", ch + marks),
                    upper=ch.isupper(),
                    accent=not ACCENTS.isdisjoint(marks),
                    dialytika=DIALYTIKA in marks,
                )
            )
        else:
            raw.append(decomposed[i:j])
        i = j
    if raw:
        items.append(unicodedata.normalize("NFC", "".join(raw)))
    return items


def _word_to_latin(word: list[_Letter], scheme: Scheme, all_caps: bool) -> str:
    pieces: list[tuple[str, bool]] = []  # (latin, source letter was a capital)
    n = len(word)
    i = 0
    while i < n:
        letter = word[i]
        b0 = letter.base
        nxt = word[i + 1] if i + 1 < n else None
        if nxt is not None:
            pair = b0 + nxt.base
            # A tonos on the first vowel or a dialytika on the second splits a vowel digraph.
            split = letter.accent or nxt.dialytika
            out: str | None = None
            if pair in scheme.u_digraphs and not split:
                after = word[i + 2].base if i + 2 < n else ""
                voiced, voiceless = scheme.u_digraphs[pair]
                out = voiced if after in _VOICED_AFTER_U else voiceless
            elif pair in scheme.vowel_digraphs and not split:
                out = scheme.vowel_digraphs[pair]
            elif pair == "μπ":
                at_edge = i == 0 or i + 2 == n
                out = scheme.mp[0] if at_edge else scheme.mp[1]
            elif pair in scheme.consonant_digraphs:
                if i == 0 and pair in scheme.initial_digraphs:
                    out = scheme.initial_digraphs[pair]
                else:
                    out = scheme.consonant_digraphs[pair]
            if out is not None:
                pieces.append((out, letter.upper))
                i += 2
                continue
        single = scheme.letters.get(b0)
        if single is None:  # archaic letters (ϝ, ϙ, ϡ ...) pass through without marks
            pieces.append((unicodedata.normalize("NFC", b0), letter.upper))
        else:
            pieces.append((single, letter.upper))
        i += 1

    if all_caps:
        return "".join(latin for latin, _ in pieces).upper()
    return "".join(latin[:1].upper() + latin[1:] if cap else latin for latin, cap in pieces)


def transliterate(text: str, scheme: Scheme) -> str:
    """Transliterate the Greek words in ``text`` with ``scheme``; everything else passes through."""
    # Group the letters into words; everything between words stays a plain string.
    segments: list[list[_Letter] | str] = []
    for item in _tokenize(text):
        if isinstance(item, _Letter):
            if segments and isinstance(segments[-1], list):
                segments[-1].append(item)
            else:
                segments.append([item])
        else:
            segments.append(item)

    caps = _caps_segments(segments)
    out: list[str] = []
    for segment, all_caps in zip(segments, caps, strict=True):
        if isinstance(segment, str):
            out.append(segment)
        else:
            out.append(_word_to_latin(segment, scheme, all_caps))
    return "".join(out)


def _is_caps_word(word: list[_Letter]) -> bool:
    return len(word) >= 2 and all(letter.upper for letter in word)


def _caps_segments(segments: list[list[_Letter] | str]) -> list[bool]:
    """Which segments are Greek words to write in all caps?

    All-caps words are, and so is a single capital letter whose nearest Greek word before or
    after is one. Other single capitals in between are skipped, so every initial in
    "Χ. Θ. ΨΑΛΤΗΣ" counts. Text containing other letters ends the search, so "Θ. Smith" is not
    affected by a capitalised Greek word further away.
    """
    caps = [isinstance(s, list) and _is_caps_word(s) for s in segments]
    result = caps.copy()
    for order in (range(len(segments)), range(len(segments) - 1, -1, -1)):
        near_caps = False
        for k in order:
            segment = segments[k]
            if isinstance(segment, str):
                near_caps = near_caps and not any(ch.isalpha() for ch in segment)
            elif len(segment) == 1 and segment[0].upper:
                result[k] = result[k] or near_caps
            else:
                near_caps = caps[k]
    return result


#: Removed / rewritten before transliterating.
_PREPARE = {**DELETE_INVISIBLE, **SPACING_YPOGEGRAMMENI}


def to_latin(text: str, *, scheme: SchemeName = "elot743") -> str:
    """Transliterate Greek to Latin.

    Schemes:

    - ``"elot743"`` (default): the Greek standard ELOT 743 (= UN / ISO 843 transcription).
      Digraphs are applied longest match first; a tonos on the first vowel or a dialytika on
      the second keeps two vowels apart ("άυλος" -> "aylos", "αϋπνία" -> "aypnia").
    - ``"simple"``: for slugs and casual display. Like ``elot743`` but η, ι, υ, ει, οι, υι
      all become "i", ξ becomes "ks", αυ / ευ are always "av" / "ev", and γκ at the start of a
      word is "g".

    Case follows the source word: an all-caps word (two or more letters) gives all caps,
    otherwise a capital letter capitalizes only the first Latin letter of its output. A
    single capital letter next to an all-caps word is part of an all-caps line and gives
    all caps too ("Θ. ΠΑΠΑΔΟΠΟΥΛΟΣ" -> "TH. PAPADOPOULOS").
    Non-Greek text passes through unchanged, except that invisible format characters (soft
    hyphen, zero-width joiners, BOM) are removed so they cannot split a word.

    >>> to_latin("Θεσσαλονίκη")
    'Thessaloniki'
    >>> to_latin("ΘΕΣΣΑΛΟΝΙΚΗ")
    'THESSALONIKI'
    >>> to_latin("Ευάγγελος Μπάμπης, αυτός")
    'Evangelos Bampis, aftos'
    >>> to_latin("Ψυχικό", scheme="simple")
    'Psichiko'
    """
    try:
        table = SCHEMES[scheme]
    except KeyError:
        raise ValueError(f"Unknown scheme {scheme!r}; expected one of {sorted(SCHEMES)}") from None
    return transliterate(text.translate(_PREPARE), table)

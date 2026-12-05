"""Coloration C++ en HTML (chat de l'assistant et app iPhone), avec les couleurs du thème."""
import html
import re

from .editor import ARDUINO, MOTS_CLES

_MOTS, _ARD = set(MOTS_CLES), set(ARDUINO)
_JETONS = re.compile(r"""
    (?P<comment>//[^\n]*|/\*.*?(?:\*/|$))
  | (?P<prepro>^[ \t]*\#[^\n]*)
  | (?P<chaine>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
  | (?P<nombre>\b(?:0x[0-9A-Fa-f]+|0b[01]+|\d+\.?\d*[fFuUlL]*)\b)
  | (?P<ident>[A-Za-z_]\w*)
""", re.VERBOSE | re.DOTALL | re.MULTILINE)


def jetons(code: str):
    """Liste de (texte, clé de couleur ou None)."""
    res, pos = [], 0
    for m in _JETONS.finditer(code):
        if m.start() > pos:
            res.append((code[pos:m.start()], None))
        genre = m.lastgroup
        if genre == "ident":
            genre = "mot" if m.group() in _MOTS else "arduino" if m.group() in _ARD else None
        res.append((m.group(), genre))
        pos = m.end()
    res.append((code[pos:], None))
    return res


def lignes_html(code: str, t: dict) -> list[str]:
    """Une chaîne HTML par ligne (les spans ne débordent jamais d'une ligne)."""
    lignes = [""]
    for texte, genre in jetons(code):
        for i, morceau in enumerate(texte.split("\n")):
            if i:
                lignes.append("")
            if morceau:
                m = html.escape(morceau)
                lignes[-1] += f'<span style="color:{t[genre]}">{m}</span>' if genre else m
    return lignes


def bloc_html(code: str, t: dict) -> str:
    return "<br>".join(l.replace("  ", "&nbsp; ") or "&nbsp;" for l in lignes_html(code, t))

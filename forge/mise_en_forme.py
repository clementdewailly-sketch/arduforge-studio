"""Mise en forme du code (Ctrl+T) : remet l'indentation d'aplomb selon les accolades.

Seuls les espaces au début des lignes changent : le code lui-même n'est jamais touché. Sont laissées telles
quelles les lignes du préprocesseur (#…) ; la suite d'un commentaire /* … */ et les lignes qui continuent une
parenthèse ouverte suivent simplement leur première ligne (l'alignement choisi par l'auteur est gardé).
"""
import re

PAS = "  "  # deux espaces, comme l'indentation automatique de l'éditeur
_CAS = re.compile(r"(?:case\b.*|default\s*):(?!:)")
_SANS_ACCOLADE = re.compile(r"(?:(?:else\s+)?if|for|while)\s*\(.*\)|else|do")


def _analyser(ligne: str, dans_comm: bool):
    """Code utile de la ligne (chaînes et commentaires vidés) et état « dans un commentaire /* » en fin de ligne."""
    utile, i, n = [], 0, len(ligne)
    while i < n:
        if dans_comm:
            fin = ligne.find("*/", i)
            if fin < 0:
                return "".join(utile), True
            i, dans_comm = fin + 2, False
            continue
        ch = ligne[i]
        if ligne.startswith("//", i):
            break
        if ligne.startswith("/*", i):
            dans_comm, i = True, i + 2
            continue
        if ch in "\"'":
            j = i + 1
            while j < n and ligne[j] != ch:
                j += 2 if ligne[j] == "\\" else 1
            utile.append(ch + ch)
            i = j + 1
            continue
        utile.append(ch)
        i += 1
    return "".join(utile), dans_comm


def indentations(texte: str) -> list[str | None]:
    """Pour chaque ligne, la nouvelle indentation (None = ligne laissée telle quelle)."""
    res = []
    blocs: list[bool] = []  # une entrée par accolade ouverte : True si c'est le bloc d'un switch
    parentheses = 0
    dans_comm = False
    suspendu = False  # ligne précédente : if (…) / else / for (…) sans accolade
    decalage = 0  # déplacement appliqué à la dernière ligne réindentée (suivi par ses lignes de continuation)
    for ligne in texte.split("\n"):
        brut = ligne.strip()
        debut_comm, debut_par = dans_comm, parentheses
        utile, dans_comm = _analyser(ligne, dans_comm)
        code = utile.strip()

        avant = len(ligne) - len(ligne.lstrip())
        if not brut:
            res.append("")
        elif brut.startswith("#") and not debut_comm and debut_par == 0:
            res.append(None)
        elif debut_comm or debut_par > 0:
            if "\t" in ligne[:avant]:
                res.append(None)
            else:
                res.append(" " * max(0, avant + decalage))
        else:
            fermes = len(re.match(r"[})\]]*", code.replace(" ", "")).group(0).replace(")", "").replace("]", ""))
            ouverts = blocs[:max(0, len(blocs) - fermes)]
            niveau = sum(2 if sw else 1 for sw in ouverts)
            if ouverts and ouverts[-1] and _CAS.match(code):
                niveau -= 1  # case / default : un cran de moins que les instructions du switch
            if suspendu and not code.startswith("{"):
                niveau += 1
            res.append(PAS * niveau)
            decalage = len(res[-1]) - avant if "\t" not in ligne[:avant] else 0

        # accolades et parenthèses de la ligne
        for m in re.finditer(r"[{}()]", utile):
            ch = m.group()
            if ch == "{":
                blocs.append(bool(re.search(r"\bswitch\s*\(", utile[:m.start()])))
            elif ch == "}" and blocs:
                blocs.pop()
            elif ch == "(":
                parentheses += 1
            elif ch == ")":
                parentheses = max(0, parentheses - 1)
        if code and not debut_comm and debut_par == 0 and not brut.startswith("#"):
            suspendu = bool(_SANS_ACCOLADE.fullmatch(re.sub(r"^\}\s*", "", code))) and parentheses == 0
    return res


def mettre_en_forme(texte: str) -> str:
    lignes = texte.split("\n")
    return "\n".join(l if ind is None else (ind + l.lstrip() if l.strip() else "")
                     for l, ind in zip(lignes, indentations(texte)))

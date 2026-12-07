"""Génère installateur/notes.txt (page « Nouveautés » de l'installateur) depuis NOUVEAUTES.md."""
import re
from pathlib import Path

racine = Path(__file__).resolve().parent.parent
md = (racine / "NOUVEAUTES.md").read_text(encoding="utf-8")
sections = re.split(r"^## ", md, flags=re.M)[1:3]  # les deux dernières versions
lignes = []
for sec in sections:
    titre, _, corps = sec.partition("\n")
    lignes += [titre.replace("Nouveautés de la", "Version").strip(), ""]
    for l in corps.splitlines():
        l = re.sub(r"\*\*(.+?)\*\*", r"\1", l).replace("`", "").rstrip()
        if l.strip() and not l.lstrip().startswith("- ") and lignes and lignes[-1].strip():
            lignes[-1] += " " + l.strip()  # suite d'une puce coupée sur plusieurs lignes
            continue
        if l.strip():
            lignes.append(re.sub(r"^(\s*)- ", lambda m: m.group(1) + "• ", l))
    lignes.append("")
# UTF-8 avec BOM : Inno Setup affiche alors correctement les accents
(Path(__file__).parent / "notes.txt").write_text("\n".join(lignes).strip() + "\n", encoding="utf-8-sig")

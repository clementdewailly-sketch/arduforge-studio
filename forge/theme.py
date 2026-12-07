"""Directions artistiques : palette de l'interface + coloration du code.

Thèmes intégrés (THEMES) + thèmes personnels (PERSO) enregistrés en JSON.
Toutes les couleurs sont validées (#rrggbb) avant d'entrer dans la feuille de style.
"""
import json
import re
from pathlib import Path
from string import Template

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

# Chaque thème : interface (fond, surface…) + éditeur (editeur, mot, chaine…) + console.
THEMES = {
    "graphite": {
        "titre": "Graphite", "sombre": True,
        "fond": "#161618", "surface": "#1c1c1f", "surface2": "#26262a", "bordure": "#2c2c31",
        "texte": "#e6e6e9", "texte2": "#8e8e96", "texte3": "#55555c", "accent": "#8b9cff",
        "accent_texte": "#0f1020",
        "editeur": "#1a1a1d", "ligne": "#212125", "num": "#45454c", "num_fond": "#1a1a1d",
        "selection": "#33395a", "controle": "#c3a6ff", "mot": "#c3a6ff", "arduino": "#7fd1c7", "chaine": "#e8b88a",
        "nombre": "#f2a3a3", "comment": "#5f6068", "prepro": "#8b9cff",
        "variable": "#a9c7ff", "fonction": "#f5d48f", "classe": "#82d2ce", "constante": "#ffab70",
        "badge_ino": "#8b9cff", "badge_h": "#c3a6ff", "badge_cpp": "#7fd1c7",
        "erreur": "#ff7b7b", "succes": "#7ddc9a", "info": "#8b9cff",
    },
    "cuivre": {
        "titre": "Cuivre", "sombre": True,
        "fond": "#111214", "surface": "#16181b", "surface2": "#1f2227", "bordure": "#2a2d34",
        "texte": "#ece4dc", "texte2": "#9b948c", "texte3": "#5d5852", "accent": "#e8874c",
        "accent_texte": "#1f0e04",
        "editeur": "#141619", "ligne": "#1a1d21", "num": "#4b4740", "num_fond": "#141619",
        "selection": "#3b2b20", "controle": "#ff8f66", "mot": "#e2ad7c", "arduino": "#5ad1c0", "chaine": "#a7d58c",
        "nombre": "#f2c46d", "comment": "#6c665f", "prepro": "#d590c8",
        "variable": "#e8ddd2", "fonction": "#ffb27a", "classe": "#7fd6c2", "constante": "#f4cf86",
        "badge_ino": "#e8874c", "badge_h": "#d590c8", "badge_cpp": "#5ad1c0",
        "erreur": "#f2706b", "succes": "#8fd17a", "info": "#6fb3e8",
    },
    "emeraude": {
        "titre": "Émeraude", "sombre": True, "fond": "#0a1411", "surface": "#0e1b17", "surface2": "#14271f", "bordure": "#1c392c", "texte": "#dcefe6", "texte2": "#7fa595", "texte3": "#4b6a5d", "accent": "#34d399", "accent_texte": "#03241a", "editeur": "#0c1814", "ligne": "#11211b", "num": "#365649", "selection": "#1b4434", "controle": "#6ee7b7", "mot": "#5eead4", "arduino": "#a3e635", "chaine": "#fcd34d", "nombre": "#fb923c", "comment": "#4f6f62", "prepro": "#c4b5fd", "variable": "#d1fae5", "fonction": "#fde68a", "classe": "#67e8f9", "constante": "#fdba74", "badge_ino": "#34d399", "badge_h": "#c4b5fd", "badge_cpp": "#67e8f9", "erreur": "#f87171", "succes": "#4ade80", "info": "#60a5fa",
    },
    "diamant": {
        "titre": "Diamant", "sombre": False, "fond": "#f3f6fb", "surface": "#ffffff", "surface2": "#e8eef7", "bordure": "#d5deeb", "texte": "#1b2433", "texte2": "#5c6a80", "texte3": "#9ba8bb", "accent": "#0ea5e9", "accent_texte": "#ffffff", "editeur": "#ffffff", "ligne": "#f1f6fc", "num": "#a4b1c4", "selection": "#cfeafb", "controle": "#7c3aed", "mot": "#2563eb", "arduino": "#0891b2", "chaine": "#059669", "nombre": "#c2410c", "comment": "#94a3b8", "prepro": "#db2777", "variable": "#1e3a8a", "fonction": "#a16207", "classe": "#0e7490", "constante": "#be123c", "badge_ino": "#0ea5e9", "badge_h": "#7c3aed", "badge_cpp": "#0891b2", "erreur": "#dc2626", "succes": "#16a34a", "info": "#2563eb",
    },
    "rubis": {
        "titre": "Rubis", "sombre": True, "fond": "#13090c", "surface": "#1a0d11", "surface2": "#251318", "bordure": "#3a1c24", "texte": "#f3dfe3", "texte2": "#a8868d", "texte3": "#6b4e55", "accent": "#f43f5e", "accent_texte": "#2b0710", "editeur": "#170b0f", "ligne": "#201015", "num": "#5b3a42", "selection": "#4a1a26", "controle": "#fb7185", "mot": "#f9a8d4", "arduino": "#fbbf24", "chaine": "#86efac", "nombre": "#fdba74", "comment": "#6e5158", "prepro": "#c4b5fd", "variable": "#ffe4e6", "fonction": "#fcd34d", "classe": "#f0abfc", "constante": "#fb923c", "badge_ino": "#f43f5e", "badge_h": "#c4b5fd", "badge_cpp": "#fbbf24", "erreur": "#ff6b6b", "succes": "#86efac", "info": "#93c5fd",
    },
    "saphir": {
        "titre": "Saphir", "sombre": True, "fond": "#090e1d", "surface": "#0d142d", "surface2": "#141e40", "bordure": "#1d2b55", "texte": "#dde6ff", "texte2": "#8594c0", "texte3": "#4b5885", "accent": "#5b8cff", "accent_texte": "#050b24", "editeur": "#0b1227", "ligne": "#101933", "num": "#3a4775", "selection": "#1f3270", "controle": "#a5b4fc", "mot": "#93c5fd", "arduino": "#22d3ee", "chaine": "#a7f3d0", "nombre": "#fcd34d", "comment": "#4f5c8a", "prepro": "#f0abfc", "variable": "#e0e7ff", "fonction": "#fde68a", "classe": "#67e8f9", "constante": "#fdba74", "badge_ino": "#5b8cff", "badge_h": "#f0abfc", "badge_cpp": "#22d3ee", "erreur": "#fb7185", "succes": "#86efac", "info": "#93c5fd",
    },
    "amethyste": {
        "titre": "Améthyste", "sombre": True, "fond": "#110b19", "surface": "#170f22", "surface2": "#211631", "bordure": "#332348", "texte": "#ece2fb", "texte2": "#a092bb", "texte3": "#63567a", "accent": "#a78bfa", "accent_texte": "#170a2e", "editeur": "#140d1f", "ligne": "#1b1328", "num": "#4d3f66", "selection": "#3b2a5c", "controle": "#c4b5fd", "mot": "#f0abfc", "arduino": "#5eead4", "chaine": "#bef264", "nombre": "#fdba74", "comment": "#64587c", "prepro": "#f9a8d4", "variable": "#ede9fe", "fonction": "#fde68a", "classe": "#67e8f9", "constante": "#fda4af", "badge_ino": "#a78bfa", "badge_h": "#f9a8d4", "badge_cpp": "#5eead4", "erreur": "#fb7185", "succes": "#86efac", "info": "#93c5fd",
    },
    "or": {
        "titre": "Or", "sombre": True, "fond": "#13100a", "surface": "#1a160d", "surface2": "#252013", "bordure": "#3a301b", "texte": "#f5ecd6", "texte2": "#a89a78", "texte3": "#6b5f44", "accent": "#f5c542", "accent_texte": "#261c02", "editeur": "#16120b", "ligne": "#1e190f", "num": "#574b31", "selection": "#45381a", "controle": "#fcd34d", "mot": "#fdba74", "arduino": "#5eead4", "chaine": "#bef264", "nombre": "#f9a8d4", "comment": "#6e6248", "prepro": "#c4b5fd", "variable": "#fef3c7", "fonction": "#fb923c", "classe": "#67e8f9", "constante": "#fca5a5", "badge_ino": "#f5c542", "badge_h": "#c4b5fd", "badge_cpp": "#5eead4", "erreur": "#f87171", "succes": "#a3e635", "info": "#93c5fd",
    },
    "minuit": {
        "titre": "Minuit", "sombre": True,
        "fond": "#0c111b", "surface": "#111827", "surface2": "#182235", "bordure": "#1e2a40",
        "texte": "#dbe3f0", "texte2": "#7d8aa3", "texte3": "#4a566d", "accent": "#2dd4bf",
        "accent_texte": "#04201c",
        "editeur": "#0f1522", "ligne": "#141d2d", "num": "#38445a", "num_fond": "#0f1522",
        "selection": "#1d3a48", "controle": "#7aa2f7", "mot": "#7aa2f7", "arduino": "#2dd4bf", "chaine": "#9ece6a",
        "nombre": "#ff9e64", "comment": "#4b5872", "prepro": "#bb9af7",
        "variable": "#c0caf5", "fonction": "#e0af68", "classe": "#73daca", "constante": "#ffc777",
        "badge_ino": "#2dd4bf", "badge_h": "#bb9af7", "badge_cpp": "#7aa2f7",
        "erreur": "#f7768e", "succes": "#9ece6a", "info": "#7aa2f7",
    },
    "nord": {
        "titre": "Nord", "sombre": True,
        "fond": "#2b303b", "surface": "#2e3440", "surface2": "#3b4252", "bordure": "#3b4252",
        "texte": "#e5e9f0", "texte2": "#9aa3b5", "texte3": "#616e88", "accent": "#88c0d0",
        "accent_texte": "#1d232d",
        "editeur": "#2e3440", "ligne": "#343b49", "num": "#4c566a", "num_fond": "#2e3440",
        "selection": "#434c5e", "controle": "#81a1c1", "mot": "#81a1c1", "arduino": "#8fbcbb", "chaine": "#a3be8c",
        "nombre": "#b48ead", "comment": "#616e88", "prepro": "#5e81ac",
        "variable": "#d8dee9", "fonction": "#88c0d0", "classe": "#8fbcbb", "constante": "#d08770",
        "badge_ino": "#88c0d0", "badge_h": "#b48ead", "badge_cpp": "#81a1c1",
        "erreur": "#bf616a", "succes": "#a3be8c", "info": "#88c0d0",
    },
    "papier": {
        "titre": "Papier", "sombre": False,
        "fond": "#f5f3ee", "surface": "#fbfaf7", "surface2": "#ebe8e1", "bordure": "#e0dcd3",
        "texte": "#2b2925", "texte2": "#7c776d", "texte3": "#b3ada2", "accent": "#c4572b",
        "accent_texte": "#ffffff",
        "editeur": "#fbfaf7", "ligne": "#f3f0ea", "num": "#bdb7ab", "num_fond": "#fbfaf7",
        "selection": "#f3d9cc", "controle": "#8a3ffc", "mot": "#8a3ffc", "arduino": "#0f7b6c", "chaine": "#b5492b",
        "nombre": "#a86b00", "comment": "#a8a297", "prepro": "#c4572b",
        "variable": "#2b4c7e", "fonction": "#795e26", "classe": "#0f7b6c", "constante": "#9a3412",
        "badge_ino": "#c4572b", "badge_h": "#8a3ffc", "badge_cpp": "#0f7b6c",
        "erreur": "#c43d3d", "succes": "#2f8a4f", "info": "#3e6fb0",
    },
    "arduino": {
        "titre": "Atelier", "sombre": False,
        "fond": "#f2f6f7", "surface": "#ffffff", "surface2": "#e6eef0", "bordure": "#d6e2e5",
        "texte": "#1e2c31", "texte2": "#687c83", "texte3": "#a8b8bd", "accent": "#00979d",
        "accent_texte": "#ffffff",
        "editeur": "#ffffff", "ligne": "#f2f8f9", "num": "#a8b8bd", "num_fond": "#ffffff",
        "selection": "#c9ecee", "controle": "#00818a", "mot": "#00818a", "arduino": "#d35400", "chaine": "#005c5f",
        "nombre": "#8a5a00", "comment": "#95a5a6", "prepro": "#728e00",
        "variable": "#34495e", "fonction": "#8e44ad", "classe": "#16a085", "constante": "#00979d",
        "badge_ino": "#00979d", "badge_h": "#d35400", "badge_cpp": "#728e00",
        "erreur": "#d0342c", "succes": "#2e8b57", "info": "#00979d",
    },
    "vscode_sombre": {
        "titre": "VS Code sombre", "sombre": True, "mots_gras": False,
        "fond": "#181818", "surface": "#1f1f1f", "surface2": "#2b2b2b", "bordure": "#2b2b2b",
        "texte": "#cccccc", "texte2": "#9d9d9d", "texte3": "#6e7681", "accent": "#0078d4",
        "accent_texte": "#ffffff",
        "editeur": "#1f1f1f", "ligne": "#282828", "num": "#6e7681", "num_fond": "#1f1f1f",
        "selection": "#264f78", "controle": "#c586c0", "mot": "#569cd6", "arduino": "#dcdcaa",
        "chaine": "#ce9178", "nombre": "#b5cea8", "comment": "#6a9955", "prepro": "#c586c0",
        "variable": "#9cdcfe", "fonction": "#dcdcaa", "classe": "#4ec9b0", "constante": "#4fc1ff",
        "badge_ino": "#4fc1ff", "badge_h": "#c586c0", "badge_cpp": "#4ec9b0",
        "erreur": "#f14c4c", "succes": "#23d18b", "info": "#3794ff",
    },
    "vscode_clair": {
        "titre": "VS Code clair", "sombre": False, "mots_gras": False,
        "fond": "#f8f8f8", "surface": "#ffffff", "surface2": "#f0f0f0", "bordure": "#e5e5e5",
        "texte": "#3b3b3b", "texte2": "#616161", "texte3": "#8b949e", "accent": "#005fb8",
        "accent_texte": "#ffffff",
        "editeur": "#ffffff", "ligne": "#f5f5f5", "num": "#6e7681", "num_fond": "#ffffff",
        "selection": "#add6ff", "controle": "#af00db", "mot": "#0000ff", "arduino": "#795e26",
        "chaine": "#a31515", "nombre": "#098658", "comment": "#008000", "prepro": "#af00db",
        "variable": "#001080", "fonction": "#795e26", "classe": "#267f99", "constante": "#0070c1",
        "badge_ino": "#005fb8", "badge_h": "#af00db", "badge_cpp": "#267f99",
        "erreur": "#e51400", "succes": "#388a34", "info": "#1a85ff",
    },
}
ANCIENS = {"sombre": "graphite", "clair": "papier"}  # anciens réglages
# Thèmes « minerais » : chacun a son ambiance (transition entre les vues, effet au clic), utilisée quand
# le profil de transition est « Selon le thème ».
AMBIANCES = {"cuivre": ("onde", "onde"), "emeraude": ("facettes", "onde"), "diamant": ("eclat", "etincelles"),
             "rubis": ("braise", "onde"), "saphir": ("onde", "onde"), "amethyste": ("geode", "onde"),
             "or": ("paillettes", "etincelles"), "obsidienne": ("reflet", "onde")}
MINERAIS_VARIANTES = {
    "cuivre_clair": {"titre": "Cuivre", "sombre": False, "fond": "#f7f2ee", "surface": "#fffdfb", "surface2": "#f0e7e0", "bordure": "#e3d6cc", "texte": "#2b211b", "texte2": "#7a6a5f", "texte3": "#b3a397", "accent": "#c2602d", "accent_texte": "#ffffff", "editeur": "#fffdfb", "ligne": "#f6efe9", "num": "#b9aa9e", "selection": "#f6dccb", "controle": "#b4441f", "mot": "#9a5b2e", "arduino": "#0f766e", "chaine": "#4d7c0f", "nombre": "#b45309", "comment": "#a89a8e", "prepro": "#a2477a", "variable": "#3f2d22", "fonction": "#8a4b08", "classe": "#0e7490", "constante": "#b91c1c", "badge_ino": "#c2602d", "badge_h": "#a2477a", "badge_cpp": "#0e7490", "erreur": "#c62828", "succes": "#2e7d32", "info": "#1d4ed8", "num_fond": "#fffdfb"},
    "emeraude_clair": {"titre": "Émeraude", "sombre": False, "fond": "#f1f8f4", "surface": "#ffffff", "surface2": "#e4f1ea", "bordure": "#cfe3d8", "texte": "#13261d", "texte2": "#557565", "texte3": "#97b2a4", "accent": "#059669", "accent_texte": "#ffffff", "editeur": "#ffffff", "ligne": "#f0f8f3", "num": "#9db5a9", "selection": "#c9eedc", "controle": "#047857", "mot": "#0f766e", "arduino": "#4d7c0f", "chaine": "#a16207", "nombre": "#c2410c", "comment": "#94ab9f", "prepro": "#6d28d9", "variable": "#14532d", "fonction": "#92400e", "classe": "#0e7490", "constante": "#b91c1c", "badge_ino": "#059669", "badge_h": "#6d28d9", "badge_cpp": "#0e7490", "erreur": "#dc2626", "succes": "#15803d", "info": "#2563eb", "num_fond": "#ffffff"},
    "diamant_sombre": {"titre": "Diamant", "sombre": True, "fond": "#0b1016", "surface": "#10161e", "surface2": "#17202b", "bordure": "#233040", "texte": "#e6f1fb", "texte2": "#8aa0b6", "texte3": "#52647a", "accent": "#38bdf8", "accent_texte": "#03141f", "editeur": "#0e141b", "ligne": "#131b24", "num": "#3e4f63", "selection": "#173a52", "controle": "#c4b5fd", "mot": "#7dd3fc", "arduino": "#5eead4", "chaine": "#a7f3d0", "nombre": "#fda4af", "comment": "#536579", "prepro": "#f0abfc", "variable": "#e0f2fe", "fonction": "#fde68a", "classe": "#99f6e4", "constante": "#fdba74", "badge_ino": "#38bdf8", "badge_h": "#c4b5fd", "badge_cpp": "#5eead4", "erreur": "#fb7185", "succes": "#86efac", "info": "#7dd3fc", "num_fond": "#0e141b"},
    "rubis_clair": {"titre": "Rubis", "sombre": False, "fond": "#fbf3f4", "surface": "#ffffff", "surface2": "#f6e4e7", "bordure": "#ebd1d6", "texte": "#2a1418", "texte2": "#7d5a61", "texte3": "#b8979d", "accent": "#e11d48", "accent_texte": "#ffffff", "editeur": "#ffffff", "ligne": "#fcf1f3", "num": "#c2a3a9", "selection": "#fbd3dc", "controle": "#be123c", "mot": "#9d174d", "arduino": "#b45309", "chaine": "#15803d", "nombre": "#c2410c", "comment": "#b29aa0", "prepro": "#7c3aed", "variable": "#4c0519", "fonction": "#92400e", "classe": "#a21caf", "constante": "#c2410c", "badge_ino": "#e11d48", "badge_h": "#7c3aed", "badge_cpp": "#b45309", "erreur": "#b91c1c", "succes": "#15803d", "info": "#1d4ed8", "num_fond": "#ffffff"},
    "saphir_clair": {"titre": "Saphir", "sombre": False, "fond": "#f2f5fd", "surface": "#ffffff", "surface2": "#e5ebfa", "bordure": "#d0daf2", "texte": "#141d36", "texte2": "#56627f", "texte3": "#9aa5c0", "accent": "#2f5be7", "accent_texte": "#ffffff", "editeur": "#ffffff", "ligne": "#f2f5fd", "num": "#a0abc5", "selection": "#d6e0fb", "controle": "#4338ca", "mot": "#1d4ed8", "arduino": "#0e7490", "chaine": "#047857", "nombre": "#b45309", "comment": "#98a3bd", "prepro": "#a21caf", "variable": "#1e3a8a", "fonction": "#92400e", "classe": "#0e7490", "constante": "#c2410c", "badge_ino": "#2f5be7", "badge_h": "#a21caf", "badge_cpp": "#0e7490", "erreur": "#dc2626", "succes": "#15803d", "info": "#1d4ed8", "num_fond": "#ffffff"},
    "amethyste_clair": {"titre": "Améthyste", "sombre": False, "fond": "#f7f3fc", "surface": "#ffffff", "surface2": "#ede5f8", "bordure": "#ddd0ef", "texte": "#22163a", "texte2": "#6a5c85", "texte3": "#ab9fc2", "accent": "#7c3aed", "accent_texte": "#ffffff", "editeur": "#ffffff", "ligne": "#f8f4fd", "num": "#b0a4c6", "selection": "#e4d6fb", "controle": "#6d28d9", "mot": "#a21caf", "arduino": "#0f766e", "chaine": "#4d7c0f", "nombre": "#c2410c", "comment": "#a99ebf", "prepro": "#be185d", "variable": "#3b0764", "fonction": "#92400e", "classe": "#0e7490", "constante": "#b91c1c", "badge_ino": "#7c3aed", "badge_h": "#be185d", "badge_cpp": "#0f766e", "erreur": "#dc2626", "succes": "#15803d", "info": "#2563eb", "num_fond": "#ffffff"},
    "or_clair": {"titre": "Or", "sombre": False, "fond": "#fbf7ec", "surface": "#fffdf7", "surface2": "#f4ecd6", "bordure": "#e8dcbb", "texte": "#2a2210", "texte2": "#776a48", "texte3": "#b3a684", "accent": "#b8860b", "accent_texte": "#ffffff", "editeur": "#fffdf7", "ligne": "#faf5e6", "num": "#bcae88", "selection": "#f6e7b4", "controle": "#a16207", "mot": "#b45309", "arduino": "#0f766e", "chaine": "#4d7c0f", "nombre": "#be185d", "comment": "#b0a385", "prepro": "#6d28d9", "variable": "#422006", "fonction": "#c2410c", "classe": "#0e7490", "constante": "#b91c1c", "badge_ino": "#b8860b", "badge_h": "#6d28d9", "badge_cpp": "#0f766e", "erreur": "#b91c1c", "succes": "#3f6212", "info": "#1d4ed8", "num_fond": "#fffdf7"},
    "obsidienne": {"titre": "Obsidienne", "sombre": True, "fond": "#08080a", "surface": "#0e0e12", "surface2": "#16161c", "bordure": "#24242c", "texte": "#e8e6ef", "texte2": "#8c8a99", "texte3": "#55535f", "accent": "#b48cff", "accent_texte": "#12061f", "editeur": "#0b0b0e", "ligne": "#121217", "num": "#3d3b47", "selection": "#2a2340", "controle": "#c4b5fd", "mot": "#93c5fd", "arduino": "#5eead4", "chaine": "#bef264", "nombre": "#fda4af", "comment": "#57556a", "prepro": "#f0abfc", "variable": "#ede9fe", "fonction": "#fde68a", "classe": "#67e8f9", "constante": "#fdba74", "badge_ino": "#b48cff", "badge_h": "#f0abfc", "badge_cpp": "#5eead4", "erreur": "#fb7185", "succes": "#86efac", "info": "#93c5fd", "num_fond": "#0b0b0e"},
    "obsidienne_clair": {"titre": "Obsidienne", "sombre": False, "fond": "#f3f3f6", "surface": "#fbfbfd", "surface2": "#e7e7ee", "bordure": "#d6d6e0", "texte": "#17161d", "texte2": "#5d5b6b", "texte3": "#a09eae", "accent": "#6d4bd8", "accent_texte": "#ffffff", "editeur": "#fbfbfd", "ligne": "#f1f1f6", "num": "#a6a4b4", "selection": "#ded5fb", "controle": "#5b21b6", "mot": "#1d4ed8", "arduino": "#0f766e", "chaine": "#4d7c0f", "nombre": "#be123c", "comment": "#9d9bab", "prepro": "#a21caf", "variable": "#1e1b4b", "fonction": "#92400e", "classe": "#0e7490", "constante": "#c2410c", "badge_ino": "#6d4bd8", "badge_h": "#a21caf", "badge_cpp": "#0f766e", "erreur": "#dc2626", "succes": "#15803d", "info": "#1d4ed8", "num_fond": "#fbfbfd"},
}
THEMES.update(MINERAIS_VARIANTES)
for _m in THEMES.values():
    _m.setdefault("num_fond", _m["editeur"])
# ordre d'affichage : chaque minerai en sombre puis en clair, puis les thèmes classiques
MINERAIS = ["cuivre", "cuivre_clair", "emeraude", "emeraude_clair", "diamant_sombre", "diamant", "rubis", "rubis_clair",
            "saphir", "saphir_clair", "amethyste", "amethyste_clair", "or", "or_clair", "obsidienne", "obsidienne_clair"]
THEMES = {k: THEMES[k] for k in MINERAIS + [k for k in THEMES if k not in MINERAIS]}


def mineral(nom: str) -> str:
    """'emeraude_clair' -> 'emeraude' (pour retrouver l'ambiance du minerai)."""
    return nom.replace("_clair", "").replace("_sombre", "")
DEFAUT = "cuivre"  # thème de la marque, pour les nouvelles installations
APERCU = "__apercu__"  # thème temporaire pendant l'édition

GROUPES = [
    ("Interface", [("fond", "Fond"), ("surface", "Surfaces"), ("surface2", "Surfaces secondaires"),
                   ("bordure", "Bordures"), ("texte", "Texte"), ("texte2", "Texte secondaire"),
                   ("texte3", "Texte discret"), ("accent", "Accent"), ("accent_texte", "Texte sur l'accent")]),
    ("Éditeur", [("editeur", "Fond du code"), ("ligne", "Ligne courante"), ("selection", "Sélection"),
                 ("num", "Numéros de ligne"), ("num_fond", "Fond des numéros")]),
    ("Coloration du code", [("controle", "Mots de contrôle (if, for, return…)"), ("mot", "Mots de type (int, void…)"), ("arduino", "Fonctions Arduino"), ("chaine", "Chaînes"),
                            ("nombre", "Nombres"), ("comment", "Commentaires"), ("prepro", "#include / #define")]),
    ("Tes symboles et constantes", [("constante", "Constantes (OUTPUT, HIGH…)"),
                                    ("variable", "Variables"), ("fonction", "Fonctions"),
                                    ("classe", "Classes et types")]),
    ("Fichiers", [("badge_ino", "Programme .ino"), ("badge_h", "En-têtes .h"), ("badge_cpp", "Sources .cpp")]),
    ("Console", [("erreur", "Erreurs"), ("succes", "Succès"), ("info", "Informations")]),
]
CLES = [cle for _, groupe in GROUPES for cle, _ in groupe]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PERSO: dict[str, dict] = {}


def _fichier_perso() -> Path:
    d = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    d.mkdir(parents=True, exist_ok=True)
    return d / "themes_perso.json"


def nettoyer(d: dict, base: dict | None = None) -> dict:
    """Thème complet et sûr : clés connues seulement, couleurs #rrggbb, le reste vient de la base."""
    base = base or THEMES[DEFAUT]
    t = dict(base)
    t["titre"] = str(d.get("titre", "Perso")).strip()[:40] or "Perso"
    t["sombre"] = bool(d.get("sombre", base["sombre"]))
    t["mots_gras"] = bool(d.get("mots_gras", base.get("mots_gras", True)))
    for cle in CLES:
        v = d.get(cle)
        if isinstance(v, str) and HEX.match(v):
            t[cle] = v.lower()
    # thème perso créé avant ces couleurs : on les déduit de ses propres couleurs
    for cle, source in (("variable", "texte"), ("fonction", "arduino"), ("classe", "prepro"), ("constante", "nombre"),
                        ("controle", "mot")):
        if not (isinstance(d.get(cle), str) and HEX.match(d[cle])) and isinstance(d.get(source), str) \
                and HEX.match(d[source]):
            t[cle] = d[source].lower()
    return t


def charger_perso():
    PERSO.clear()
    try:
        data = json.loads(_fichier_perso().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    for cle, t in (data.items() if isinstance(data, dict) else []):
        if isinstance(t, dict) and re.fullmatch(r"perso_\w{1,40}", cle):
            PERSO[cle] = nettoyer(t)


def _ecrire_perso():
    f = _fichier_perso()
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({k: v for k, v in PERSO.items() if k != APERCU}, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(f)


def sauver_perso(t: dict, cle: str | None = None) -> str:
    if not cle:
        base = re.sub(r"\W+", "_", t.get("titre", "theme").lower()).strip("_")[:24] or "theme"
        cle, n = f"perso_{base}", 2
        while cle in PERSO:
            cle, n = f"perso_{base}_{n}", n + 1
    PERSO[cle] = nettoyer(t)
    _ecrire_perso()
    return cle


def supprimer_perso(cle: str):
    if PERSO.pop(cle, None):
        _ecrire_perso()


def apercu(t: dict) -> str:
    PERSO[APERCU] = nettoyer(t)
    return APERCU


def tous() -> dict:
    return {**THEMES, **{k: v for k, v in PERSO.items() if k != APERCU}}


# --------------------------------------------------------------------------
# Presets de couleurs par catégorie du code, indépendants du thème :
# chacun a une teinte pour les thèmes sombres et une pour les thèmes clairs.
# --------------------------------------------------------------------------
PRESETS = {
    "variable": [("bleu_ciel", "Bleu ciel", "#9cdcfe", "#001080"), ("lavande", "Lavande", "#c0caf5", "#4c4f8f"),
                 ("neutre", "Neutre doux", "#e0e0e0", "#333333"), ("menthe", "Menthe", "#7ee0c3", "#0f766e"),
                 ("peche", "Pêche", "#ffc6a5", "#9a4a1f"), ("rose", "Rose", "#f5a9d0", "#a3195b")],
    "fonction": [("jaune_vscode", "Jaune VS Code", "#dcdcaa", "#795e26"), ("or", "Or", "#e0af68", "#8a6100"),
                 ("bleu", "Bleu", "#82aaff", "#1f5fbf"), ("vert", "Vert", "#a6e3a1", "#2e7d32"),
                 ("cyan", "Cyan", "#89ddff", "#00799e"), ("corail", "Corail", "#ff9e80", "#b33d1c")],
    "constante": [("bleu_vif", "Bleu vif", "#4fc1ff", "#0070c1"), ("orange", "Orange", "#ffab70", "#b35900"),
                  ("violet", "Violet", "#c792ea", "#7b30d0"), ("rouge_doux", "Rouge doux", "#ff7a85", "#c0283a"),
                  ("jaune", "Jaune", "#ffd866", "#946c00"), ("turquoise", "Turquoise", "#2dd4bf", "#00897b")],
    "classe": [("turquoise_vscode", "Turquoise VS Code", "#4ec9b0", "#267f99"), ("menthe", "Menthe", "#73daca", "#0f7b6c"),
               ("ambre", "Ambre", "#ffcb6b", "#9a6700"), ("bleu", "Bleu", "#7aa2f7", "#2f5bb7"),
               ("rose", "Rose", "#f38ba8", "#b4235a"), ("violet", "Violet", "#cba6f7", "#6f42c1")],
    "controle": [("violet_vscode", "Violet VS Code", "#c586c0", "#af00db"), ("rose", "Rose", "#ff79c6", "#c2185b"),
                 ("bleu", "Bleu", "#82aaff", "#1f5fbf"), ("orange", "Orange", "#ff9e64", "#b35900"),
                 ("rouge_doux", "Rouge doux", "#f7768e", "#c0283a"), ("lavande", "Lavande", "#bb9af7", "#6f42c1")],
    "mot": [("bleu_vscode", "Bleu VS Code", "#569cd6", "#0000ff"), ("bleu_nuit", "Bleu nuit", "#7aa2f7", "#2f5bb7"),
            ("violet", "Violet", "#c792ea", "#7b30d0"), ("cyan", "Cyan", "#89ddff", "#00799e"),
            ("turquoise", "Turquoise", "#4ec9b0", "#267f99"), ("corail", "Corail", "#ff9e80", "#b33d1c")],
    "chaine": [("orange_vscode", "Orange VS Code", "#ce9178", "#a31515"), ("vert", "Vert", "#9ece6a", "#2e7d32"),
               ("jaune", "Jaune", "#e6db74", "#946c00"), ("rose", "Rose", "#f5a9d0", "#a3195b"),
               ("menthe", "Menthe", "#a6e3a1", "#0f766e"), ("peche", "Pêche", "#ffc6a5", "#9a4a1f")],
    "nombre": [("vert_vscode", "Vert pâle VS Code", "#b5cea8", "#098658"), ("orange", "Orange", "#ff9e64", "#b35900"),
               ("violet", "Violet", "#ae81ff", "#7b30d0"), ("rose", "Rose", "#f38ba8", "#b4235a"),
               ("jaune", "Jaune", "#ffd866", "#946c00"), ("cyan", "Cyan", "#89ddff", "#00799e")],
    "comment": [("vert_vscode", "Vert VS Code", "#6a9955", "#008000"), ("gris", "Gris", "#7f848e", "#8b949e"),
                ("gris_bleute", "Gris bleuté", "#565f89", "#6a737d"), ("olive", "Olive", "#8a9a5b", "#5f7a3a"),
                ("sable", "Sable", "#a89984", "#8c7b65"), ("lavande_pale", "Lavande pâle", "#8b8bb5", "#7a7aa8")],
    "prepro": [("violet_vscode", "Violet VS Code", "#c586c0", "#af00db"), ("rose", "Rose", "#ff79c6", "#c2185b"),
               ("bleu", "Bleu", "#569cd6", "#0000ff"), ("gris", "Gris", "#9d9d9d", "#6e7681"),
               ("orange", "Orange", "#ffab70", "#b35900"), ("turquoise", "Turquoise", "#2dd4bf", "#00897b")],
    "arduino": [("jaune_vscode", "Jaune VS Code", "#dcdcaa", "#795e26"), ("turquoise_arduino", "Turquoise Arduino", "#2dd4bf", "#00979d"),
                ("orange_arduino", "Orange Arduino", "#ff9e64", "#d35400"), ("bleu", "Bleu", "#82aaff", "#1f5fbf"),
                ("vert", "Vert", "#a6e3a1", "#2e7d32"), ("or", "Or", "#e0af68", "#8a6100")],
}
NOMS_CATEGORIES = {
    "variable": "Variables", "fonction": "Fonctions", "constante": "Constantes", "classe": "Classes et types",
    "controle": "Mots de contrôle", "mot": "Mots de type", "chaine": "Chaînes", "nombre": "Nombres",
    "comment": "Commentaires", "prepro": "#include / #define", "arduino": "Fonctions Arduino",
}
PRESETS_ACTIFS: dict[str, str] = {}  # catégorie -> id du preset (absent = couleur du thème)


def definir_presets(choix: dict):
    """Ne garde que des choix connus (le réglage vient d'un fichier, il peut être abîmé)."""
    PRESETS_ACTIFS.clear()
    for cat, pid in (choix or {}).items():
        if cat in PRESETS and any(p[0] == pid for p in PRESETS[cat]):
            PRESETS_ACTIFS[cat] = pid


def couleur_preset(cat: str, pid: str, sombre: bool) -> str | None:
    p = next((p for p in PRESETS.get(cat, []) if p[0] == pid), None)
    return (p[2] if sombre else p[3]) if p else None


def nom_theme(nom: str) -> str:
    nom = ANCIENS.get(nom, nom)
    return nom if nom in THEMES or nom in PERSO else DEFAUT


def get(nom: str, presets: bool = True) -> dict:
    """Thème complet ; les presets actifs remplacent la couleur de leur catégorie (sauf pendant
    l'édition d'un thème, pour voir ses propres couleurs)."""
    nom = nom_theme(nom)
    t = PERSO.get(nom) or THEMES[nom]
    if not presets or nom == APERCU or not PRESETS_ACTIFS:
        return t
    t = dict(t)
    for cat, pid in PRESETS_ACTIFS.items():
        couleur = couleur_preset(cat, pid, t["sombre"])
        if couleur:
            t[cat] = couleur
    return t


QSS = Template("""
* { outline: 0; }
QMainWindow, QDialog { background: $fond; }
QMainWindow::separator { background: $bordure; width: 1px; height: 1px; }
QMainWindow::separator:hover { background: $accent; }

QMenuBar { background: $fond; border-bottom: 1px solid $bordure; padding: 3px 6px; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: 6px; color: $texte2; }
QMenuBar::item:selected { background: $surface2; color: $texte; }
QMenu { background: $surface; border: 1px solid $bordure; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 6px; color: $texte; }
QMenu::item:selected { background: $accent_doux; }
QMenu::item:disabled { color: $texte3; }
QMenu::separator { height: 1px; background: $bordure; margin: 5px 8px; }

QToolBar { background: $fond; border: none; border-bottom: 1px solid $bordure; padding: 7px 10px; spacing: 4px; }
QToolBar::separator { width: 1px; background: $bordure; margin: 5px 8px; }
QToolButton { background: transparent; color: $texte2; padding: 6px 12px; border-radius: 8px; border: none; }
QToolButton:hover { background: $surface2; color: $texte; }
QToolButton:checked { background: $accent_doux; color: $accent; }
QToolButton:disabled { color: $texte3; }
QToolButton#primaire { background: $accent; color: $accent_texte; font-weight: 600; padding: 6px 16px; }
QToolButton#primaire:hover { background: $accent_hover; }
QToolButton#primaire:disabled { background: $surface2; color: $texte3; }

QDockWidget { color: $texte2; titlebar-close-icon: url($ic_dock_fermer); titlebar-normal-icon: url($ic_dock_flotter); }
QDockWidget::title { background: $fond; padding: 9px 12px 5px 12px; text-align: left; }
QDockWidget > QWidget { background: $fond; }

QTabWidget::pane { border: none; border-top: 1px solid $bordure; }
QTabBar { background: $fond; qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; color: $texte2; padding: 9px 16px; border: none;
               border-bottom: 2px solid transparent; margin-right: 2px; }
QTabBar::tab:hover:!selected { color: $texte; }
QTabBar::tab:selected { color: $texte; }
QTabBar::close-button { image: url($ic_fermer); subcontrol-position: right; margin: 2px; border-radius: 4px; }
QTabBar::close-button:hover { background: $surface2; }
QDockWidget::close-button, QDockWidget::float-button { border: none; background: transparent; padding: 1px; border-radius: 4px; icon-size: 12px; }
QDockWidget::close-button:hover, QDockWidget::float-button:hover { background: $surface2; }

QPushButton { background: $surface2; color: $texte; border: 1px solid $bordure; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { border-color: $accent; }
QPushButton:pressed { background: $accent_doux; }
QPushButton:checked { background: $accent; color: $accent_texte; border-color: $accent; }
QPushButton:disabled { color: $texte3; }
QPushButton:default { background: $accent; color: $accent_texte; border-color: $accent; }

QLineEdit, QComboBox, QSpinBox, QFontComboBox {
    background: $surface; color: $texte; border: 1px solid $bordure; border-radius: 8px;
    padding: 6px 9px; selection-background-color: $accent; selection-color: $accent_texte; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: $accent; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: $surface; color: $texte; border: 1px solid $bordure;
    selection-background-color: $accent_doux; selection-color: $texte; padding: 4px; }

QTreeView, QListView { background: $fond; color: $texte; border: none; }
QTreeView::item, QListView::item { padding: 5px 6px; border-radius: 6px; }
QTreeView::item:hover, QListView::item:hover { background: $surface2; }
QTreeView::item:selected, QListView::item:selected { background: $accent_doux; color: $texte; }

QFrame#carteProjet { background: $surface; border: 1px solid $bordure; border-radius: 12px; }
QComboBox#selecteurProjet { background: transparent; border: none; font-size: 16px; font-weight: 700; padding: 0; }
QLabel#puce { background: $accent_doux; color: $accent; border-radius: 9px; padding: 3px 10px; font-size: 11px; }
QToolButton#lien { color: $accent; padding: 4px 8px; border-radius: 6px; }
QToolButton#lien:hover { background: $accent_doux; }
QToolButton#lien::menu-indicator { image: none; width: 0; }
QLabel#toast { background: $surface; color: $texte; border: 1px solid $bordure; border-radius: 10px;
               padding: 9px 16px; font-weight: 600; }
QFrame#infobulle { background: $surface; border: 1px solid $bordure; border-radius: 10px; }
QFrame#infobulle QLabel { color: $texte; background: transparent; }
QFrame#bandeau { background: $accent_doux; border-bottom: 1px solid $bordure; }
QFrame#bandeau QLabel { color: $texte; }
QPushButton#lienBandeau { background: transparent; border: none; color: $accent; padding: 6px 10px; }
QPushButton#lienBandeau:hover { text-decoration: underline; }
QFrame#barreContexte { background: $editeur; border-bottom: 1px solid $bordure; }
QTreeView#explorateur { background: $fond; selection-background-color: transparent; show-decoration-selected: 0; }
QTreeView#explorateur::item, QTreeView#explorateur::item:hover, QTreeView#explorateur::item:selected,
QTreeView#explorateur::branch:selected, QTreeView#explorateur::branch:hover { background: transparent; }
QPushButton#pastille { border-radius: 6px; padding: 0; }
QListView#completion { background: $surface; border: 1px solid $bordure; border-radius: 8px; padding: 4px; }
QTreeView#raccourcis { show-decoration-selected: 0; }
QTreeView#raccourcis::branch { background: transparent; }

QPlainTextEdit { background: $surface; color: $texte; border: none;
                 selection-background-color: $selection; selection-color: $texte; }
QLabel#discret { color: $texte2; }
QLabel#grandTitre { color: $texte; font-size: 22px; font-weight: 800; }
QLabel#section { color: $texte2; font-size: 11px; font-weight: 600; }

QCheckBox { spacing: 8px; color: $texte; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 5px; border: 1px solid $texte3; background: $surface; }
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QRadioButton { spacing: 8px; color: $texte; font-weight: 600; }
QRadioButton::indicator { width: 14px; height: 14px; border-radius: 8px; border: 1px solid $texte3; background: $surface; }
QRadioButton::indicator:hover { border-color: $accent; }
QRadioButton::indicator:checked { background: $accent; border: 3px solid $surface; }

QStatusBar { background: $fond; color: $texte2; border-top: 1px solid $bordure; }
QStatusBar QLabel { color: $texte2; padding: 0 8px; }
QToolTip { background: $surface; color: $texte; border: 1px solid $bordure; padding: 7px 10px; border-radius: 6px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle { background: $barre; border-radius: 3px; }
QScrollBar::handle:vertical { min-height: 32px; }
QScrollBar::handle:horizontal { min-width: 32px; }
QScrollBar::handle:hover { background: $texte3; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
""")


def _rgba(hexa, alpha):
    c = QColor(hexa)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


ICONES = {
    "fermer": '<path d="M4 4l8 8M12 4l-8 8" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>',
    "flotter": '<rect x="3.5" y="3.5" width="9" height="9" rx="2" fill="none" stroke="{c}" stroke-width="1.4"/>',
}
# version cadrée serré pour les petits boutons des panneaux (Qt les réduit beaucoup)
ICONES_SERREES = {"dock_fermer": ICONES["fermer"], "dock_flotter": ICONES["flotter"]}


def _icones(couleur) -> dict:
    """Petites icônes SVG dans la couleur du thème (Qt ne recolore pas les images en QSS)."""
    dossier = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / "icones"
    dossier.mkdir(parents=True, exist_ok=True)
    chemins = {}
    for nom, forme in {**ICONES, **ICONES_SERREES}.items():
        f = dossier / f"{nom}_{couleur.lstrip('#')}.svg"
        vue = "2.5 2.5 11 11" if nom.startswith("dock") else "0 0 16 16"
        if not f.exists():
            f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="{vue}">'
                         + forme.replace("{c}", couleur) + "</svg>", encoding="utf-8")
        chemins[f"ic_{nom}"] = f.as_posix()
    return chemins


def appliquer(app: QApplication, nom: str):
    t = get(nom)
    from PySide6.QtWidgets import QProxyStyle
    if not isinstance(app.style(), QProxyStyle):  # le style « réactif » (animations.py) enveloppe Fusion
        app.setStyle("Fusion")
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: t["fond"], QPalette.ColorRole.WindowText: t["texte"],
        QPalette.ColorRole.Base: t["surface"], QPalette.ColorRole.AlternateBase: t["surface2"],
        QPalette.ColorRole.Text: t["texte"], QPalette.ColorRole.Button: t["surface2"],
        QPalette.ColorRole.ButtonText: t["texte"], QPalette.ColorRole.Highlight: t["accent"],
        QPalette.ColorRole.HighlightedText: t["accent_texte"], QPalette.ColorRole.ToolTipBase: t["surface"],
        QPalette.ColorRole.ToolTipText: t["texte"], QPalette.ColorRole.PlaceholderText: t["texte3"],
        QPalette.ColorRole.Link: t["accent"], QPalette.ColorRole.Mid: t["bordure"],
    }
    for role, couleur in roles.items():
        p.setColor(role, QColor(couleur))
    for role in (QPalette.ColorRole.ButtonText, QPalette.ColorRole.Text, QPalette.ColorRole.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, role, QColor(t["texte3"]))
    app.setPalette(p)
    accent = QColor(t["accent"])
    app.setStyleSheet(QSS.substitute(
        t, accent_doux=_rgba(t["accent"], 0.16 if t["sombre"] else 0.12),
        accent_hover=(accent.lighter(112) if t["sombre"] else accent.darker(110)).name(),
        barre=_rgba(t["texte"], 0.16), **_icones(t["texte2"])))

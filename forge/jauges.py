"""Jauges Flash / RAM dans la barre d'état, mises à jour après chaque compilation."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from .animations import Anim, duree

ORANGE = "#f59e0b"
SEUIL_RAM = 0.75  # au-delà, la pile peut écraser les variables : plantages aléatoires


def _octets(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " octets"


def niveau(cle: str, part: float) -> str:
    """'ok', 'attention' ou 'danger' selon le remplissage."""
    if cle == "ram":
        return "danger" if part > SEUIL_RAM else "attention" if part > 0.6 else "ok"
    return "danger" if part >= 0.95 else "attention" if part >= 0.8 else "ok"


class JaugesMemoire(QWidget):
    def __init__(self, theme_fn, parent=None):
        super().__init__(parent)
        self.theme_fn = theme_fn
        self.valeurs: dict[str, tuple[int, int]] = {}
        self.affiche = {"flash": 0.0, "ram": 0.0}
        self.anim = None
        self.hide()

    def sizeHint(self):
        return QSize(250, 18)

    def definir(self, memoire: dict):
        self.valeurs = memoire
        if not memoire:
            self.hide()
            return
        self.setFixedWidth(self._largeur())
        self.show()
        lignes = ["Mémoire après la dernière compilation"]
        for cle, nom in (("flash", "Flash (programme)"), ("ram", "RAM (variables)")):
            if cle in memoire:
                u, m = memoire[cle]
                lignes.append(f"{nom} : {_octets(u)} sur {_octets(m)} ({round(100 * u / m)} %)")
        if "ram" in memoire and memoire["ram"][0] / memoire["ram"][1] > SEUIL_RAM:
            lignes.append("RAM presque pleine : la carte risque de planter au hasard. Mets les textes fixes dans "
                          "la Flash avec F(\"…\").")
        self.setToolTip("\n".join(lignes))
        depart = dict(self.affiche)
        cibles = {k: (v[0] / v[1] if v[1] else 0.0) for k, v in memoire.items()}

        def pas(t):
            for k in ("flash", "ram"):
                self.affiche[k] = depart.get(k, 0.0) + (cibles.get(k, 0.0) - depart.get(k, 0.0)) * t
            self.update()

        self.anim = Anim(self, duree(500), pas).start()

    def paintEvent(self, _):
        t = self.theme_fn()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 0.0
        for cle, nom in (("flash", "Flash"), ("ram", "RAM")):
            if cle not in self.valeurs:
                continue
            u, m = self.valeurs[cle]
            vraie = u / m if m else 0.0
            couleur = {"ok": t["succes"], "attention": ORANGE, "danger": t["erreur"]}[niveau(cle, vraie)]
            p.setPen(QColor(t["texte2"]))
            largeur = p.fontMetrics().horizontalAdvance(nom)
            p.drawText(QRectF(x, 0, largeur + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, nom)
            x += largeur + 6
            barre = QRectF(x, self.height() / 2 - 3, 56, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["surface2"]))
            p.drawRoundedRect(barre, 3, 3)
            plein = QRectF(barre)
            plein.setWidth(max(0.0, min(1.0, self.affiche.get(cle, 0.0))) * barre.width())
            p.setBrush(QColor(couleur))
            p.drawRoundedRect(plein, 3, 3)
            x += barre.width() + 6
            texte = f"{round(100 * vraie)} %"
            p.setPen(QColor(couleur if niveau(cle, vraie) != "ok" else t["texte2"]))
            lt = p.fontMetrics().horizontalAdvance(texte)
            p.drawText(QRectF(x, 0, lt + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, texte)
            x += lt + 16
        p.end()

    def _largeur(self) -> int:
        fm, x = self.fontMetrics(), 0
        for cle, nom in (("flash", "Flash"), ("ram", "RAM")):
            if cle in self.valeurs:
                x += fm.horizontalAdvance(nom) + 6 + 56 + 6 + fm.horizontalAdvance("100 %") + 16
        return x

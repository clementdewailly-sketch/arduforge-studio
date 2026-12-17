"""Animations courtes et réactions au survol, pour une interface fluide et douce pour les yeux.

Trois niveaux (Affichage > Apparence) : complètes, réduites (plus courtes), désactivées.
Toutes les durées passent par duree() : rien ne bloque l'interface, tout reste interruptible.
"""
import html
import math
import re
import time

import shiboken6
from PySide6.QtCore import (QEasingCurve, QElapsedTimer, QEvent, QObject, QPersistentModelIndex, QPoint, QPointF,
                            QRect, QRectF, QTimer, Qt)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QApplication, QDialog, QGraphicsOpacityEffect,
                               QLabel, QPlainTextEdit, QProxyStyle, QPushButton, QStackedWidget, QStyle, QTabBar,
                               QTabWidget, QToolButton, QToolTip, QWidget)

NIVEAUX = {"completes": ("Complètes", 1.0), "reduites": ("Réduites", 0.5), "aucune": ("Désactivées", 0.0)}
PROFILS = {"theme": "Selon le thème (minerais)", "onde": "Onde (impact sur l'eau)",
           "facettes": "Facettes (émeraude)", "eclat": "Éclat prismatique (diamant)", "braise": "Braises (rubis)",
           "geode": "Géode (améthyste)", "paillettes": "Paillettes (or)", "reflet": "Reflet (obsidienne)",
           "glisse": "Glissé",
           "balayage": "Balayage lumineux", "zoom": "Zoom doux", "fondu": "Fondu"}
AMPLITUDES = {"discrete": ("Discrète", 0.6), "normale": ("Normale", 1.0), "forte": ("Forte", 1.5)}
_facteur = 1.0
_profil = "theme"
_ambiance = ("onde", "onde")  # (transition, effet au clic) du thème actif
_amplitude = 1.0
_ondes_clic = True
_dernier_clic: tuple[QPoint, float] | None = None  # position globale et heure du dernier clic
_theme: dict = {}


def definir(niveau: str, theme: dict | None = None):
    global _facteur
    _facteur = NIVEAUX.get(niveau, NIVEAUX["completes"])[1]
    if theme:
        _theme.update(theme)
    app = QApplication.instance()
    if app:  # effets natifs de Windows pour les menus, listes et infobulles
        for effet in (Qt.UIEffect.UI_AnimateMenu, Qt.UIEffect.UI_FadeMenu, Qt.UIEffect.UI_AnimateCombo,
                      Qt.UIEffect.UI_AnimateTooltip, Qt.UIEffect.UI_FadeTooltip):
            app.setEffectEnabled(effet, _facteur > 0)


def configurer(profil: str | None = None, amplitude: str | None = None, ondes_clic: bool | None = None):
    """Profil de transition, amplitude des effets, onde au clic sur les boutons."""
    global _profil, _amplitude, _ondes_clic
    if profil is not None:
        _profil = profil if profil in PROFILS else "theme"
    if amplitude is not None:
        _amplitude = AMPLITUDES.get(amplitude, AMPLITUDES["normale"])[1]
    if ondes_clic is not None:
        _ondes_clic = bool(ondes_clic)


def definir_ambiance(nom_theme: str):
    """Ambiance du thème (minerais) : sa transition et son effet au clic."""
    global _ambiance
    from .theme import AMBIANCES, mineral
    _ambiance = AMBIANCES.get(mineral(nom_theme), ("onde", "onde"))


def profil_effectif() -> str:
    return _ambiance[0] if _profil == "theme" else _profil


def style_clic() -> str:
    return _ambiance[1] if _profil == "theme" else "onde"


def _etoile(p: QPainter, c: QPointF, r: float, couleur: QColor):
    """Petite étoile à 4 branches (éclat de pierre)."""
    chemin = QPainterPath()
    f = r * 0.22
    chemin.moveTo(c.x(), c.y() - r)
    chemin.quadTo(c.x() + f, c.y() - f, c.x() + r, c.y())
    chemin.quadTo(c.x() + f, c.y() + f, c.x(), c.y() + r)
    chemin.quadTo(c.x() - f, c.y() + f, c.x() - r, c.y())
    chemin.quadTo(c.x() - f, c.y() - f, c.x(), c.y() - r)
    p.fillPath(chemin, couleur)


def _hasard(i: int, graine: int = 0) -> float:
    """Pseudo-hasard stable (0..1) : les mêmes éclats à chaque image de l'animation."""
    x = math.sin(i * 12.9898 + graine * 78.233) * 43758.5453
    return x - math.floor(x)


def definir_theme(theme: dict):
    _theme.clear()
    _theme.update(theme)


def actives() -> bool:
    return _facteur > 0


def duree(ms: int) -> int:
    return int(ms * _facteur)


# --------------------------------------------------------------------------
# Horloge d'images : toutes les animations avancent au rythme de l'écran (60, 120, 144 Hz…)
# --------------------------------------------------------------------------
class _Horloge(QObject):
    """Un seul minuteur précis pour toute l'application, calé sur la fréquence de l'écran le plus rapide.

    Qt anime par défaut à ~60 images/s ; ici on suit l'écran (jusqu'à 240 Hz). La position de chaque
    animation est calculée d'après le temps réel écoulé : une image sautée ne ralentit rien.
    """

    def __init__(self):
        super().__init__()
        self.abonnes: list = []
        self.minuteur = QTimer(self)
        self.minuteur.setTimerType(Qt.TimerType.PreciseTimer)
        self.minuteur.timeout.connect(self._tic)

    @staticmethod
    def frequence() -> float:
        app = QApplication.instance()
        try:
            hz = max((e.refreshRate() for e in app.screens()), default=60.0)
        except Exception:
            hz = 60.0
        return max(60.0, min(240.0, hz or 60.0))

    def intervalle(self) -> int:
        return max(4, int(1000 / self.frequence()))

    def ajouter(self, a):
        if a not in self.abonnes:
            self.abonnes.append(a)
        if not self.minuteur.isActive():
            self.minuteur.start(self.intervalle())

    def retirer(self, a):
        if a in self.abonnes:
            self.abonnes.remove(a)
        if not self.abonnes:
            self.minuteur.stop()

    def _tic(self):
        for a in list(self.abonnes):
            if shiboken6.isValid(a):
                a._avancer()
            else:
                self.retirer(a)


_horloge: _Horloge | None = None


def horloge() -> _Horloge:
    global _horloge
    if _horloge is None:
        _horloge = _Horloge()
    return _horloge


class Anim(QObject):
    """Animation de depart à arrivee en `ms`, rythmée par l'horloge d'images ; pas(v) à chaque image."""

    def __init__(self, parent: QObject, ms: int, pas, fin=None, courbe=QEasingCurve.Type.OutCubic,
                 depart: float = 0.0, arrivee: float = 1.0):
        super().__init__(parent)
        self.ms, self.pas, self.fin = max(1, int(ms)), pas, fin
        self.courbe = QEasingCurve(courbe)
        self.depart, self.arrivee, self.valeur = float(depart), float(arrivee), float(depart)
        self.chrono = QElapsedTimer()
        self.en_cours = False

    def start(self):
        self.chrono.start()
        self.en_cours = True
        horloge().ajouter(self)
        self._appliquer(0.0)
        return self

    def stop(self):
        self.en_cours = False
        horloge().retirer(self)

    def _avancer(self):
        x = min(1.0, self.chrono.nsecsElapsed() / (self.ms * 1e6))
        if not self._appliquer(x):
            return
        if x >= 1.0:
            self.stop()
            if self.fin:
                try:
                    self.fin()
                except RuntimeError:
                    pass
            self.deleteLater()

    def _appliquer(self, x: float) -> bool:
        self.valeur = self.depart + (self.arrivee - self.depart) * self.courbe.valueForProgress(x)
        try:
            self.pas(self.valeur)
            return True
        except RuntimeError:  # widget détruit pendant l'animation
            self.stop()
            return False


# --------------------------------------------------------------------------
# Fondus
# --------------------------------------------------------------------------
def fondu_entree(widget: QWidget, ms=160):
    """Fait apparaître un widget (fenêtre : opacité ; widget enfant : effet d'opacité)."""
    d = duree(ms)
    if d <= 0:
        return
    for ancienne in widget.findChildren(Anim, "_fondu", Qt.FindChildOption.FindDirectChildrenOnly):
        ancienne.stop()
        ancienne.deleteLater()
    if widget.isWindow():
        widget.setWindowOpacity(0.0)
        a = Anim(widget, d, widget.setWindowOpacity)
    else:
        effet = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effet)
        a = Anim(widget, d, effet.setOpacity, lambda: widget.setGraphicsEffect(None))  # rendu net une fois fini
    a.setObjectName("_fondu")
    a.start()


# --------------------------------------------------------------------------
# Transitions entre pages (Accueil ↔ éditeur, onglets, panneaux) : glissé + fondu aux couleurs du thème
# --------------------------------------------------------------------------
class _Transition(QWidget):
    """Voile posé sur la zone qui change, qui anime le passage de l'ancienne vue à la nouvelle.

    On anime des images (aucun effet sur les vrais widgets) : fluide même avec un gros fichier ouvert.
    Profils : onde (impact sur l'eau depuis le clic), glissé, balayage lumineux, zoom doux, fondu.
    L'amplitude de l'onde suit la taille de la zone : une grande fenêtre a des cercles plus larges.
    """

    def __init__(self, hote: QWidget, zone: QRect, ancien: QPixmap | None, nouveau: QPixmap, sens: int, ms: int,
                 origine: QPoint | None = None, profil: str | None = None):
        super().__init__(hote)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setObjectName("_transition")
        self.ancien, self.nouveau, self.sens, self.p = ancien, nouveau, sens, 0.0
        self.profil = profil or profil_effectif()
        self.setGeometry(zone)
        w, h = zone.width(), zone.height()
        self.diag = math.hypot(w, h)
        self.origine = QPointF(origine) if origine is not None else QPointF(w / 2, h / 2)
        o = self.origine
        self.rayon_max = max(math.hypot(o.x() - x, o.y() - y) for x in (0, w) for y in (0, h))
        if self.profil in ("onde", "braise", "facettes", "geode", "paillettes", "eclat"):
            ms = int(ms * min(1.45, 1.0 + self.diag / 5200))  # un peu plus long sur grand écran, toujours vif
            ms = int(ms * {"facettes": 1.25, "geode": 1.3, "paillettes": 1.25, "eclat": 1.15}.get(self.profil, 1.0))
        self.raise_()
        self.show()
        courbe = QEasingCurve.Type.OutQuart if self.profil == "onde" else QEasingCurve.Type.OutCubic
        self.anim = Anim(self, ms, self._pas, self.deleteLater, courbe).start()

    def _pas(self, v):
        self.p = float(v)
        self.update()

    def _accent(self, alpha: float) -> QColor:
        c = QColor(_theme.get("accent", "#2dd4bf"))
        c.setAlphaF(max(0.0, min(1.0, alpha)))
        return c

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(_theme.get("fond", "#101418")))
        getattr(self, "_" + self.profil, self._glisse)(p)
        p.end()

    def _ancien(self, p, opacite=1.0, dx=0.0, echelle=1.0):
        if self.ancien is None:
            return
        p.save()
        p.setOpacity(max(0.0, opacite))
        if echelle != 1.0:
            c = QPointF(self.width() / 2, self.height() / 2)
            p.translate(c)
            p.scale(echelle, echelle)
            p.translate(-c)
        p.drawPixmap(QPointF(dx, 0), self.ancien)
        p.restore()

    # --- profils ---------------------------------------------------------
    def _glisse(self, p):
        d = 26 * self.sens * _amplitude
        self._ancien(p, 1.0 - self.p * 1.6, -d * self.p)
        p.setOpacity(self.p)
        p.drawPixmap(QPointF(d * (1 - self.p), 0), self.nouveau)
        if 0 < self.p < 1:
            p.setOpacity(1.0)
            p.fillRect(QRectF(0, 0, self.width() * self.p, 2), self._accent(0.55 * (1 - self.p)))

    def _fondu(self, p):
        self._ancien(p, 1.0 - self.p)
        p.setOpacity(self.p)
        p.drawPixmap(0, 0, self.nouveau)

    def _zoom(self, p):
        a = 0.035 * _amplitude
        self._ancien(p, 1.0 - self.p * 1.4, 0, 1.0 - a * self.p)
        p.save()
        p.setOpacity(self.p)
        c = QPointF(self.width() / 2, self.height() / 2)
        p.translate(c)
        e = 1.0 + a * (1 - self.p)
        p.scale(e, e)
        p.translate(-c)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()

    def _balayage(self, p):
        w, h = self.width(), self.height()
        pente = h * 0.35  # bord légèrement incliné
        x = -pente + (w + 2 * pente) * self.p
        if self.sens < 0:  # vers la gauche : on balaie depuis la droite
            p.translate(w, 0)
            p.scale(-1, 1)
        bord = QPainterPath()
        bord.moveTo(0, 0)
        bord.lineTo(x + pente, 0)
        bord.lineTo(x - pente, h)
        bord.lineTo(0, h)
        bord.closeSubpath()
        p.save()
        if self.sens < 0:  # les images, elles, ne doivent pas être retournées
            p.translate(w, 0)
            p.scale(-1, 1)
        self._ancien(p, 1.0 - self.p * 0.5)
        p.restore()
        p.save()
        p.setClipPath(bord)
        if self.sens < 0:
            p.translate(w, 0)
            p.scale(-1, 1)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        if 0 < self.p < 1:  # lueur d'accent qui suit le bord, côté nouvelle vue
            larg = 22 + 30 * _amplitude
            n = 12
            for k in range(n):
                dx = k * larg / n
                a = 0.42 * (1 - k / n) ** 2 * (1 - self.p * 0.5)
                p.setPen(QPen(self._accent(a), larg / n + 1.2))
                p.drawLine(QPointF(x + pente - dx, 0), QPointF(x - pente - dx, h))

    def _onde(self, p):
        """La nouvelle vue se révèle dans un cercle qui part du clic ; des anneaux filent devant comme sur l'eau."""
        o, t = self.origine, self.p
        r = self.rayon_max * t
        self._ancien(p, 1.0 - 0.25 * t)
        cercle = QPainterPath()
        cercle.addEllipse(o, r, r)
        p.save()
        p.setClipPath(cercle)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        if t >= 1:
            return
        amp = _amplitude * max(0.7, min(1.8, self.diag / 1500))  # amplitude liée à la taille de la fenêtre
        # lueur douce juste à l'intérieur du front de l'onde
        if r > 2:
            g = QRadialGradient(o, r)
            g.setColorAt(max(0.0, 1 - 40 * amp / r), self._accent(0.0))
            g.setColorAt(1.0, self._accent(0.32 * (1 - t)))
            anneau = QPainterPath()  # seulement la couronne : léger à dessiner même en plein écran
            anneau.addEllipse(o, r, r)
            ri = max(0.0, r - 40 * amp)
            anneau.addEllipse(o, ri, ri)
            p.fillPath(anneau, g)
        # anneaux concentriques qui s'élargissent devant le front, de plus en plus fins et transparents
        ecart = self.diag * 0.028 * amp
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self._accent(0.85 * (1 - t) ** 1.2), max(1.5, 3.2 * amp)))  # front de l'onde
        p.drawEllipse(o, r, r)
        for k in range(3):
            rk = r + ecart * (k + 0.7) * (0.4 + 0.6 * t)
            alpha = (1 - t) ** 1.3 * (0.6 / (1 + k * 0.8))
            p.setPen(QPen(self._accent(alpha), max(1.0, (2.6 - k * 0.6) * amp)))
            p.drawEllipse(o, rk, rk)
        # point d'impact : petite tache qui s'efface vite
        if t < 0.35:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._accent(0.35 * (1 - t / 0.35)))
            ri = 10 * amp * (0.6 + t * 2)
            p.drawEllipse(o, ri, ri)


_Transition_base = _Transition


class _Transition(_Transition_base):
    """Profils « minerais » : facettes, éclat, braises, géode, paillettes."""

    def _cellule(self, p, x, y, c, q):
        """Une facette de la nouvelle vue, qui grandit et s'éclaire (q de 0 à 1)."""
        e = 0.55 + 0.45 * q
        cx, cy = x + c / 2, y + c / 2
        cible = QRectF(cx - c * e / 2, cy - c * e / 2, c * e, c * e)
        p.setOpacity(min(1.0, q * 1.4))
        p.drawPixmap(cible, self.nouveau, QRectF(x, y, c, c))
        if q < 1:
            p.setOpacity(1.0)
            p.setPen(QPen(self._accent(0.55 * (1 - q)), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(cible.adjusted(0.5, 0.5, -0.5, -0.5))

    def _facettes(self, p):
        """Émeraude : la vue apparaît en facettes taillées, depuis le clic."""
        t, o = self.p, self.origine
        c = max(30.0, self.diag / (16 * max(0.6, _amplitude)))
        self._ancien(p, 1.0 - 0.35 * t)
        colonnes, lignes = int(self.width() / c) + 1, int(self.height() / c) + 1
        for i in range(colonnes):
            for j in range(lignes):
                x, y = i * c, j * c
                d = math.hypot(x + c / 2 - o.x(), y + c / 2 - o.y()) / max(1.0, self.rayon_max)
                q = max(0.0, min(1.0, (t - d * 0.55) / 0.45))
                if q >= 1:
                    p.setOpacity(1.0)
                    p.drawPixmap(QRectF(x, y, c, c), self.nouveau, QRectF(x, y, c, c))
                elif q > 0:
                    self._cellule(p, x, y, c, q)
        p.setOpacity(1.0)

    def _eclat(self, p):
        """Diamant : un front de lumière prismatique traverse la vue, avec des éclats."""
        w, h, t = self.width(), self.height(), self.p
        pente = h * 0.3
        x = -pente + (w + 2 * pente) * t
        self._ancien(p, 1.0 - t * 0.5)
        bord = QPainterPath()
        bord.moveTo(0, 0)
        bord.lineTo(x + pente, 0)
        bord.lineTo(x - pente, h)
        bord.lineTo(0, h)
        bord.closeSubpath()
        p.save()
        p.setClipPath(bord)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        if not 0 < t < 1:
            return
        larg = 26 + 30 * _amplitude
        n = 14
        for k in range(n):  # dispersion de la lumière : arc-en-ciel discret
            c = QColor.fromHsvF((k / n) * 0.83, 0.55, 1.0)
            c.setAlphaF(0.32 * math.sin(math.pi * k / n) * (1 - t * 0.4))
            dx = k * larg / n
            p.setPen(QPen(c, larg / n + 1.2))
            p.drawLine(QPointF(x + pente - dx, 0), QPointF(x - pente - dx, h))
        for i in range(int(16 * _amplitude) + 4):  # éclats le long du front
            y = _hasard(i, 1) * h
            bx = x + pente - 2 * pente * (y / max(1, h)) - _hasard(i, 2) * larg
            vie = 0.5 + 0.5 * math.sin((t * 9 + _hasard(i, 3) * 6.28))
            taille = (4 + 7 * _hasard(i, 4)) * _amplitude
            halo = QColor.fromHsvF(_hasard(i, 9) * 0.83, 0.6, 1.0 if _theme.get("sombre", True) else 0.85)
            halo.setAlphaF(0.75 * vie * (1 - t * 0.5))
            _etoile(p, QPointF(bx, y), taille, halo)
            blanc = QColor("#ffffff")
            blanc.setAlphaF(0.95 * vie * (1 - t * 0.5))
            _etoile(p, QPointF(bx, y), taille * 0.5, blanc)

    def _braise(self, p):
        """Rubis : la vue s'embrase depuis le clic, quelques braises s'envolent."""
        o, t = self.origine, self.p
        r = self.rayon_max * t
        self._ancien(p, 1.0 - 0.3 * t)
        cercle = QPainterPath()
        cercle.addEllipse(o, r, r)
        p.save()
        p.setClipPath(cercle)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        if t >= 1:
            return
        amp = _amplitude * max(0.7, min(1.6, self.diag / 1500))
        if r > 2:
            g = QRadialGradient(o, r + 30 * amp)
            g.setColorAt(max(0.0, 1 - 70 * amp / (r + 30 * amp)), self._accent(0.0))
            g.setColorAt(r / (r + 30 * amp), self._accent(0.45 * (1 - t)))
            g.setColorAt(1.0, self._accent(0.0))
            anneau = QPainterPath()
            anneau.addEllipse(o, r + 30 * amp, r + 30 * amp)
            anneau.addEllipse(o, max(0.0, r - 70 * amp), max(0.0, r - 70 * amp))
            p.fillPath(anneau, g)
        for i in range(int(22 * _amplitude) + 6):
            a = _hasard(i, 5) * 6.283
            depart = _hasard(i, 6) * 0.5
            q = (t - depart) / 0.5
            if not 0 < q < 1:
                continue
            d = r * (0.85 + 0.15 * _hasard(i, 7))
            pt = QPointF(o.x() + math.cos(a) * d, o.y() + math.sin(a) * d - q * 60 * amp)
            c = QColor("#ffb36b" if i % 3 else "#ff6b5b")
            c.setAlphaF(0.9 * (1 - q))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(pt, 1.6 * amp + 1.2, 1.6 * amp + 1.2)

    def _geode(self, p):
        """Améthyste : des cristaux poussent depuis les bords et dévoilent la vue."""
        w, h, t = self.width(), self.height(), self.p
        self._ancien(p, 1.0 - 0.3 * t)
        cristaux = QPainterPath()
        n = 6
        lignes = []
        for bord in range(4):
            longueur = w if bord in (0, 2) else h
            profond = h if bord in (0, 2) else w
            for i in range(n):
                base = (i + 0.5) / n * longueur
                large = longueur / n * (1.1 + 0.6 * _hasard(i, bord))
                depart = _hasard(i, bord + 10) * 0.25
                q = max(0.0, min(1.0, (t - depart) / 0.55))
                q = 1 - (1 - q) ** 2
                haut = q * profond * (0.5 + 0.3 * _hasard(i, bord + 20))
                pointe = base + (large * 0.3) * (_hasard(i, bord + 30) - 0.5)
                pts = [(base - large / 2, 0), (pointe, haut), (base + large / 2, 0)]
                conv = {0: lambda a, b: QPointF(a, b), 2: lambda a, b: QPointF(a, h - b),
                        1: lambda a, b: QPointF(w - b, a), 3: lambda a, b: QPointF(b, a)}[bord]
                qp = [conv(*pt) for pt in pts]
                cristaux.moveTo(qp[0])
                cristaux.lineTo(qp[1])
                cristaux.lineTo(qp[2])
                cristaux.closeSubpath()
                lignes.append(qp)
        p.save()
        p.setClipPath(cristaux)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        for a, b, c in lignes:  # facettes : une moitié éclairée, l'autre dans l'ombre
            for (u, v), alpha in (((a, b), 0.16), ((b, c), 0.05)):
                f = QPainterPath(u)
                f.lineTo(v)
                f.lineTo(QPointF((a.x() + c.x()) / 2, (a.y() + c.y()) / 2))
                f.closeSubpath()
                p.fillPath(f, self._accent(alpha * (1 - t)))
        fin = max(0.0, min(1.0, (t - 0.55) / 0.45))  # la fin se fond en douceur
        if fin > 0:
            p.setOpacity(fin * fin * (3 - 2 * fin))
            p.drawPixmap(0, 0, self.nouveau)
            p.setOpacity(1.0)
        if t < 1:
            p.setPen(QPen(self._accent(0.45 * (1 - t)), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for a, b, c in lignes:
                p.drawLine(a, b)
                p.drawLine(b, c)

    def _paillettes(self, p):
        """Or : la vue apparaît par paillettes qui scintillent."""
        w, h, t = self.width(), self.height(), self.p
        c = max(18.0, self.diag / (55 * max(0.6, _amplitude)))
        self._ancien(p, 1.0 - 0.3 * t)
        colonnes, lignes = int(w / c) + 1, int(h / c) + 1
        region = QPainterPath()
        brillent = []
        for i in range(colonnes):
            for j in range(lignes):
                seuil = _hasard(i * 131 + j, 8) * 0.8
                if t >= seuil:
                    region.addRect(i * c, j * c, c, c)
                    if t - seuil < 0.1 and _hasard(i * 7 + j, 11) < 0.28:  # une paillette sur quatre scintille
                        brillent.append((i * c + c / 2, j * c + c / 2, (t - seuil) / 0.1))
        p.save()
        p.setClipPath(region)
        p.drawPixmap(0, 0, self.nouveau)
        p.restore()
        or_ = QColor(_theme.get("accent", "#f5c542"))
        for x, y, q in brillent:
            c1 = QColor(or_)
            c1.setAlphaF(0.3 * (1 - q))
            p.fillRect(QRectF(x - c / 2, y - c / 2, c, c), c1)
            blanc = QColor("#fff6d8")
            blanc.setAlphaF(0.85 * math.sin(math.pi * q))
            _etoile(p, QPointF(x, y), c * 0.6, blanc)


    def _reflet(self, p):
        """Obsidienne : fondu sur verre noir, un reflet irisé glisse à la surface."""
        w, h, t = self.width(), self.height(), self.p
        self._ancien(p, 1.0 - t)
        p.setOpacity(t)
        p.drawPixmap(0, 0, self.nouveau)
        p.setOpacity(1.0)
        if not 0 < t < 1:
            return
        x = -w * 0.4 + w * 1.8 * t
        larg = w * 0.22 * max(0.6, _amplitude)
        g = QLinearGradient(QPointF(x - larg, 0), QPointF(x + larg, h * 0.35))
        clair = QColor("#ffffff")
        for pos, a in ((0.0, 0.0), (0.45, 0.10), (0.5, 0.20), (0.55, 0.10), (1.0, 0.0)):
            c = QColor(clair)
            c.setAlphaF(a * math.sin(math.pi * t) * (1.0 if _theme.get("sombre", True) else 0.6))
            g.setColorAt(pos, c)
        p.fillRect(self.rect(), g)
        for k in range(5):  # liseré irisé sur le bord du reflet
            c = QColor.fromHsvF(0.55 + k * 0.08, 0.5, 1.0)
            c.setAlphaF(0.22 * math.sin(math.pi * t))
            p.setPen(QPen(c, 1.5))
            dx = x + larg * 0.1 + k * 2.2
            p.drawLine(QPointF(dx - h * 0.35, h), QPointF(dx + h * 0.35, 0))


class OndeClic(QWidget):
    """Petite onde à l'endroit du clic sur un bouton ou un onglet (dans la couleur d'accent du thème)."""

    def __init__(self, cible: QWidget, pos: QPoint):
        super().__init__(cible)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(cible.rect())
        self.pos_ = QPointF(pos)
        self.rmax = max(math.hypot(pos.x() - x, pos.y() - y) for x in (0, self.width()) for y in (0, self.height()))
        self.clair = cible.objectName() == "primaire" or (isinstance(cible, QPushButton) and cible.isDefault())
        self.style = style_clic()
        self.t = 0.0
        self.show()
        self.raise_()
        Anim(self, duree(int(440 * min(1.3, _amplitude))), self._pas, self.deleteLater).start()

    def _pas(self, v):
        self.t = float(v)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bord = QPainterPath()
        bord.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(bord)
        c = QColor("#ffffff") if self.clair else QColor(_theme.get("accent", "#2dd4bf"))
        c.setAlphaF(0.30 * (1 - self.t) * min(1.0, _amplitude) * (0.6 if self.style == "etincelles" else 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        r = self.rmax * (0.25 + 0.75 * self.t)
        p.drawEllipse(self.pos_, r, r)
        if self.style == "etincelles":  # quelques éclats qui jaillissent du clic
            for i in range(6):
                a = i / 6 * 6.283 + 0.4
                d = 6 + 22 * self.t * min(1.3, _amplitude)
                e = QColor("#ffffff")
                e.setAlphaF(0.95 * (1 - self.t))
                _etoile(p, QPointF(self.pos_.x() + math.cos(a) * d, self.pos_.y() + math.sin(a) * d),
                        3.5 * (1 - 0.5 * self.t) + 1, e)
        p.end()


def _retirer_transitions(hote: QWidget):
    for t in hote.findChildren(_Transition):
        t.hide()
        t.deleteLater()


def _image(w: QWidget, zone: QRect | None = None) -> QPixmap:
    return w.grab(zone) if zone is not None else w.grab()


def _origine(hote: QWidget, zone: QRect) -> QPoint | None:
    """Point de départ de l'onde : le dernier clic (ramené dans la zone), sinon le centre."""
    if not _dernier_clic or time.monotonic() - _dernier_clic[1] > 1.5:
        return None
    pt = hote.mapFromGlobal(_dernier_clic[0]) - zone.topLeft()
    return QPoint(max(0, min(zone.width(), pt.x())), max(0, min(zone.height(), pt.y())))


def transition(hote: QWidget, changer, sens: int = 1, zone: QRect | None = None, ms: int = 300):
    """Applique changer() puis anime le passage de l'ancienne à la nouvelle vue dans `zone` de `hote`."""
    d = duree(ms)
    if d <= 0 or not hote.isVisible():
        changer()
        return
    _retirer_transitions(hote)
    zone = QRect(zone) if zone is not None else hote.rect()
    ancien = _image(hote, zone)
    changer()
    QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)  # disposition à jour avant la capture
    nouveau = _image(hote, zone)
    _Transition(hote, zone, ancien, nouveau, sens, d, _origine(hote, zone))


def apparition(w: QWidget, ms: int = 250):
    """Fait monter un widget depuis la couleur de fond du thème (panneau qui s'ouvre)."""
    d = duree(ms)
    hote = w.parentWidget()
    if d <= 0 or hote is None or not w.isVisible() or w.width() < 8:
        return
    _retirer_transitions(hote)
    _Transition(hote, w.geometry(), None, w.grab(), 1, d, _origine(hote, w.geometry()))


def _brancher_onglets(tw: QTabWidget):
    """Glissé entre les pages d'un QTabWidget, dans le sens de l'onglet choisi."""
    if tw.property("_anime"):
        return
    tw.setProperty("_anime", True)
    pile = tw.findChild(QStackedWidget)
    etat = {"avant": tw.currentIndex()}

    def change(i):
        avant, etat["avant"] = etat["avant"], i
        d = duree(280)
        if d <= 0 or not tw.isVisible() or pile is None or avant < 0 or avant == i or tw.widget(avant) is None:
            return
        _retirer_transitions(tw)
        ancien = tw.widget(avant).grab()
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        _Transition(tw, pile.geometry(), ancien, tw.widget(i).grab(), 1 if i > avant else -1, d,
                    _origine(tw, pile.geometry()))

    tw.currentChanged.connect(change)


class IndicateurOnglets(QWidget):
    """Trait d'accent qui glisse jusqu'à l'onglet choisi (remplace le soulignement statique)."""

    def __init__(self, barre: QTabBar):
        super().__init__(barre)
        self.barre = barre
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.anim: Anim | None = None
        barre.currentChanged.connect(lambda _: self.placer(True))
        barre.tabMoved.connect(lambda *_: self.placer(False))
        barre.installEventFilter(self)
        QTimer.singleShot(0, lambda: self.placer(False))

    def _cible(self) -> QRect | None:
        i = self.barre.currentIndex()
        if i < 0:
            return None
        r = self.barre.tabRect(i)
        bas = self.barre.shape() not in (QTabBar.Shape.RoundedSouth, QTabBar.Shape.TriangularSouth)
        return QRect(r.left() + 6, r.bottom() - 1 if bas else r.top(), max(0, r.width() - 12), 2)

    def placer(self, anime: bool):
        try:
            cible = self._cible()
        except RuntimeError:
            return
        if cible is None:
            self.hide()
            return
        self.show()
        self.raise_()
        if self.anim is not None and shiboken6.isValid(self.anim):
            self.anim.stop()
            self.anim.deleteLater()
        self.anim = None
        d = duree(250)
        if anime and d > 0 and self.geometry().width() > 0:
            a, b = QRectF(self.geometry()), QRectF(cible)

            def pas(v):  # interpolation en sous-pixels, arrondie à la fin seulement
                r = QRectF(a.x() + (b.x() - a.x()) * v, a.y() + (b.y() - a.y()) * v,
                           a.width() + (b.width() - a.width()) * v, a.height() + (b.height() - a.height()) * v)
                self.setGeometry(r.toAlignedRect() if v >= 1 else r.toRect())

            self.anim = Anim(self, d, pas).start()
        else:
            self.setGeometry(cible)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
            QTimer.singleShot(0, lambda: self.placer(False))
        return False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(_theme.get("accent", "#2dd4bf")))
        p.drawRoundedRect(QRectF(self.rect()), 1, 1)
        p.end()


# --------------------------------------------------------------------------
# Survol animé des boutons (Qt ne sait pas animer le QSS : on mélange les couleurs nous-mêmes)
# --------------------------------------------------------------------------
def _melange(a: QColor, b: QColor, t: float) -> str:
    return (f"rgba({round(a.red() + (b.red() - a.red()) * t)},{round(a.green() + (b.green() - a.green()) * t)},"
            f"{round(a.blue() + (b.blue() - a.blue()) * t)},{(a.alphaF() + (b.alphaF() - a.alphaF()) * t):.3f})")


def _couleurs(w) -> tuple[QColor, QColor, str] | None:
    """(couleur au repos, couleur au survol, propriété) selon le genre de bouton."""
    t = _theme
    if not t:
        return None
    nom = w.objectName()
    if nom == "primaire" or (isinstance(w, QPushButton) and w.isDefault()):
        return QColor(t["accent"]), QColor(t["accent"]).lighter(112 if t.get("sombre", True) else 92), "background"
    if nom in ("lien", "lienBandeau"):
        douce = QColor(t["accent"])
        douce.setAlphaF(0.16)
        transparent = QColor(douce)
        transparent.setAlphaF(0.0)
        return transparent, douce, "background"
    if isinstance(w, QToolButton):
        fond = QColor(t["surface2"])
        transparent = QColor(fond)
        transparent.setAlphaF(0.0)
        return transparent, fond, "background"
    if isinstance(w, QPushButton):
        return QColor(t["bordure"]), QColor(t["accent"]), "border-color"
    return None


class AnimateurSurvol(QObject):
    """Filtre d'événements global : fondu de couleur à l'entrée et à la sortie de la souris."""

    EXCLUS = {"pastille"}  # boutons dont la couleur est leur contenu (pastilles de couleur)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.anims: dict[int, Anim] = {}

    def eventFilter(self, obj, ev):
        global _dernier_clic
        t = ev.type()
        if t == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            try:
                _dernier_clic = (ev.globalPosition().toPoint(), time.monotonic())
            except AttributeError:
                pass
            if _ondes_clic and actives() and isinstance(obj, (QPushButton, QToolButton, QTabBar)) \
                    and obj.isEnabled() and obj.objectName() not in self.EXCLUS:
                OndeClic(obj, ev.position().toPoint())
        if t in (QEvent.Type.Enter, QEvent.Type.Leave) and isinstance(obj, (QPushButton, QToolButton)):
            if obj.objectName() not in self.EXCLUS and not (obj.isCheckable() and obj.isChecked()) \
                    and obj.isEnabled() and (not obj.styleSheet() or obj.property("_survol")):
                self._animer(obj, t == QEvent.Type.Enter)
        return False

    def _animer(self, w, entree: bool):
        couleurs = _couleurs(w)
        if not couleurs or not actives():
            return
        repos, survol, prop = couleurs
        cle = id(w)
        anim = self.anims.get(cle)
        vivante = anim is not None and shiboken6.isValid(anim)
        depart = anim.valeur if vivante and anim.en_cours else (0.0 if entree else 1.0)
        if vivante:
            anim.stop()
            anim.deleteLater()
        dernier = [""]

        def pas(v, w=w):
            regle = f"{prop}: {_melange(repos, survol, float(v))};"
            if regle == dernier[0]:  # même couleur qu'à l'image précédente : rien à recalculer
                return
            dernier[0] = regle
            try:
                w.setProperty("_survol", True)
                w.setStyleSheet(regle)
            except RuntimeError:  # bouton détruit pendant l'animation
                pass

        def fin(w=w, entree=entree):
            if not entree:
                try:
                    w.setStyleSheet("")  # retour au style du thème (états appuyé / coché compris)
                    w.setProperty("_survol", None)
                except RuntimeError:
                    pass
            self.anims.pop(cle, None)

        anim = Anim(w, duree(140 if entree else 210), pas, fin, depart=depart, arrivee=1.0 if entree else 0.0)
        self.anims[cle] = anim
        anim.start()


class AnimateurFenetres(QObject):
    """Entrée des fenêtres (fondu + légère montée), onglets animés partout."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.Show and isinstance(obj, QDialog) and obj.isWindow():
            self._entree(obj)
        elif t == QEvent.Type.Polish:
            if isinstance(obj, QTabWidget):
                _brancher_onglets(obj)
            elif isinstance(obj, QTabBar) and not obj.property("_indicateur"):
                obj.setProperty("_indicateur", True)
                IndicateurOnglets(obj)
            elif isinstance(obj, QAbstractItemView):  # listes et arbres : défilement au pixel, pas ligne par ligne
                obj.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        return False

    @staticmethod
    def _entree(fen: QDialog):
        d = duree(230)
        if d <= 0:
            return
        fen.setWindowOpacity(0.0)
        arrivee = fen.pos()

        def pas(v, fen=fen, arrivee=arrivee):
            fen.setWindowOpacity(float(v))
            decalage = round(12 * (1 - float(v)))
            if fen.pos().y() != arrivee.y() + decalage:  # ne déplace la fenêtre que si un pixel change
                fen.move(arrivee + QPoint(0, decalage))

        QTimer.singleShot(0, lambda: shiboken6.isValid(fen) and Anim(fen, d, pas).start())


class StyleReactif(QProxyStyle):
    """Infobulles plus rapides (350 ms au lieu de 700)."""

    def styleHint(self, hint, option=None, widget=None, retour=None):
        if hint == QStyle.StyleHint.SH_ToolTip_WakeUpDelay:
            return 350
        if hint == QStyle.StyleHint.SH_ToolTip_FallAsleepDelay:
            return 1500
        return super().styleHint(hint, option, widget, retour)

    # icônes des boîtes de message (question, info, attention, erreur) dessinées aux couleurs du thème
    _ICONES = {QStyle.StandardPixmap.SP_MessageBoxQuestion: ("?", "accent"),
               QStyle.StandardPixmap.SP_MessageBoxInformation: ("i", "info"),
               QStyle.StandardPixmap.SP_MessageBoxWarning: ("!", "#f59e0b"),
               QStyle.StandardPixmap.SP_MessageBoxCritical: ("×", "erreur")}

    def standardIcon(self, sp, option=None, widget=None):
        if sp in self._ICONES:
            from PySide6.QtGui import QFont, QIcon
            lettre, cle = self._ICONES[sp]
            couleur = QColor(_theme.get(cle, cle) if not cle.startswith("#") else cle)
            icone = QIcon()
            for t in (32, 48, 64, 96):
                pm = QPixmap(t, t)
                pm.fill(Qt.GlobalColor.transparent)
                p = QPainter(pm)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                fond = QColor(couleur)
                fond.setAlphaF(0.18)
                p.setPen(QPen(couleur, max(1.5, t / 22)))
                p.setBrush(fond)
                p.drawEllipse(QRectF(t * 0.06, t * 0.06, t * 0.88, t * 0.88))
                f = QFont()
                f.setPixelSize(int(t * 0.52))
                f.setBold(True)
                p.setFont(f)
                p.setPen(couleur)
                p.drawText(QRectF(0, 0, t, t), Qt.AlignmentFlag.AlignCenter, lettre)
                p.end()
                icone.addPixmap(pm)
            return icone
        return super().standardIcon(sp, option, widget)


# --------------------------------------------------------------------------
# Survol animé des lignes de listes dessinées à la main (délégués)
# --------------------------------------------------------------------------
class SurvolListe(QObject):
    """Donne à un délégué une intensité de survol 0→1 par ligne, animée en douceur."""

    def __init__(self, vue):
        super().__init__(vue)
        self.vue = vue
        self.niveaux: dict[QPersistentModelIndex, float] = {}
        self.cible: QPersistentModelIndex | None = None
        self.minuteur = QTimer(self, timeout=self._pas)
        self.minuteur.setTimerType(Qt.TimerType.PreciseTimer)
        self.minuteur.setInterval(horloge().intervalle())
        self.chrono = QElapsedTimer()
        vue.setMouseTracking(True)
        vue.entered.connect(self._entree)
        vue.viewport().installEventFilter(self)

    def _entree(self, index):
        self.cible = QPersistentModelIndex(index)
        self.niveaux.setdefault(self.cible, 0.0)
        self._lancer()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Leave:
            self.cible = None
            self._lancer()
        return False

    def _lancer(self):
        if not self.minuteur.isActive():
            self.chrono.start()
            self.minuteur.start()

    def _pas(self):
        d = duree(140)
        ecoule = max(1, self.chrono.restart())  # temps réel depuis l'image précédente
        pas = 1.0 if d <= 0 else ecoule / d
        fini = True
        for idx in list(self.niveaux):
            but = 1.0 if idx == self.cible else 0.0
            v = self.niveaux[idx]
            v = min(but, v + pas) if v < but else max(but, v - pas)
            if v != but:
                fini = False
            if v == 0.0 and idx != self.cible:
                del self.niveaux[idx]
            else:
                self.niveaux[idx] = v
        self.vue.viewport().update()
        if fini:
            self.minuteur.stop()

    def niveau(self, index) -> float:
        return self.niveaux.get(QPersistentModelIndex(index), 0.0)


# --------------------------------------------------------------------------
# Petite notification qui apparaît et s'efface (« Enregistré », « Compilation réussie »…)
# --------------------------------------------------------------------------
class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.effet = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effet)
        self.anim: Anim | None = None
        self.minuteur = QTimer(self, singleShot=True, timeout=self._disparaitre)

    def montrer(self, texte: str, ms=1600):
        self.setText(texte)
        self.adjustSize()
        p = self.parentWidget()
        self.move(p.width() - self.width() - 24, p.height() - self.height() - 24)
        self.raise_()
        depart = self.effet.opacity() if self.isVisible() else 0.0
        self.show()
        self._animer(depart, 1.0, 160)
        self.minuteur.start(ms)

    def _disparaitre(self):
        self._animer(self.effet.opacity(), 0.0, 300)

    def _animer(self, depart, arrivee, ms):
        if self.anim and shiboken6.isValid(self.anim):
            self.anim.stop()
            self.anim.deleteLater()
        self.anim = Anim(self, duree(ms), self.effet.setOpacity, self._fin_anim, depart=depart, arrivee=arrivee).start()

    def _fin_anim(self):
        if self.effet.opacity() == 0.0:
            self.hide()


# --------------------------------------------------------------------------
# Bande de progression (compilation, téléversement)
# --------------------------------------------------------------------------
class BandeProgression(QWidget):
    """Fine bande lumineuse aux couleurs du thème, sous la barre d'outils, pendant une opération sur la carte.

    Sans pourcentage connu, une comète la parcourt ; avec un pourcentage, elle se remplit en douceur, avec un
    reflet qui glisse dessus. À la fin, elle se remplit (succès) ou passe au rouge (échec), puis s'efface.
    """
    HAUTEUR = 3

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.accent, self.erreur = QColor("#e8874c"), QColor("#f2706b")
        self.valeur: float | None = None  # None : avancement inconnu
        self.affiche = 0.0                # valeur dessinée, qui rejoint valeur en douceur
        self.opacite = 0.0
        self.etat = "cours"               # "cours", "ok" ou "echec"
        self.chrono = QElapsedTimer()
        self._fin: int | None = None      # instant de la fin (ms)
        self._dernier = 0

    def definir_couleurs(self, accent: str, erreur: str):
        self.accent, self.erreur = QColor(accent), QColor(erreur)
        self.update()

    def demarrer(self):
        """Nouvelle étape à l'avancement inconnu (la bande reste affichée si elle l'était déjà)."""
        if not self.isVisible() or self._fin is not None:
            self.opacite = 0.0 if actives() else 1.0
            self.chrono.start()
            self._dernier = 0
        self.valeur, self.affiche, self.etat, self._fin = None, 0.0, "cours", None
        self.show()
        self.raise_()
        if actives():
            horloge().ajouter(self)
        self.update()

    def avancer(self, fraction: float):
        self.valeur = max(self.valeur or 0.0, min(1.0, fraction))
        if not actives():
            self.affiche = self.valeur
            self.update()

    def terminer(self, ok: bool):
        if not self.isVisible() or self._fin is not None:
            return
        self.etat = "ok" if ok else "echec"
        if ok:
            self.valeur = 1.0
        self._fin = self.chrono.elapsed()
        if not actives():
            self.affiche = 1.0
            self.update()
            QTimer.singleShot(500, lambda: self._fin is not None and self.hide())

    def _avancer(self):
        t = self.chrono.elapsed()
        dt, self._dernier = max(0, t - self._dernier), t
        if self._fin is None:
            self.opacite = min(1.0, t / 220)
        else:
            ecoule = t - self._fin
            self.opacite = 1.0 if ecoule < 450 else max(0.0, 1.0 - (ecoule - 450) / 500)
            if self.opacite <= 0.0:
                horloge().retirer(self)
                self.hide()
                return
        if self.valeur is not None:  # rattrapage doux, indépendant de la fréquence de l'écran
            self.affiche += (self.valeur - self.affiche) * (1.0 - math.exp(-dt / 110))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.opacite)
        w, h = self.width(), self.height()
        couleur = QColor(self.erreur if self.etat == "echec" else self.accent)
        rail = QColor(couleur)
        rail.setAlphaF(0.16)
        p.fillRect(QRectF(0, 0, w, h), rail)
        clair = QColor(couleur).lighter(145)
        t = self.chrono.elapsed() / 1000 if actives() else 0.0
        if self.valeur is None and self.etat == "cours":  # comète
            long = w * 0.28
            x = ((t / 1.5) % 1.0) * (w + long) - long if actives() else (w - long) / 2
            g = QLinearGradient(x, 0, x + long, 0)
            transparent = QColor(couleur)
            transparent.setAlphaF(0.0)
            g.setColorAt(0.0, transparent)
            g.setColorAt(0.7, couleur)
            g.setColorAt(0.95, clair)
            g.setColorAt(1.0, transparent)
            p.fillRect(QRectF(x, 0, long, h), g)
            return
        plein = w * (1.0 if self.etat == "echec" else self.affiche)
        g = QLinearGradient(0, 0, max(1.0, plein), 0)
        g.setColorAt(0.0, QColor(couleur).darker(115))
        g.setColorAt(1.0, clair)
        p.fillRect(QRectF(0, 0, plein, h), g)
        if actives() and self.etat == "cours" and plein > 24:  # reflet qui glisse sur la partie remplie
            x = ((t / 1.2) % 1.0) * plein
            reflet = QLinearGradient(x - 30, 0, x + 30, 0)
            blanc = QColor(255, 255, 255, 0)
            reflet.setColorAt(0.0, blanc)
            reflet.setColorAt(0.5, QColor(255, 255, 255, 110))
            reflet.setColorAt(1.0, blanc)
            p.fillRect(QRectF(max(0.0, x - 30), 0, min(60.0, plein - max(0.0, x - 30)), h), reflet)
        if self.etat == "cours" and 0 < plein < w:  # tête lumineuse
            halo = QRadialGradient(QPointF(plein, h / 2), 10)
            halo.setColorAt(0.0, clair)
            fin = QColor(clair)
            fin.setAlphaF(0.0)
            halo.setColorAt(1.0, fin)
            p.fillRect(QRectF(plein - 10, 0, 20, h), halo)


# --------------------------------------------------------------------------
# Infobulles des boutons et menus : titre net, raccourci mis en valeur, détails en retrait
# --------------------------------------------------------------------------
_RACCOURCI = re.compile(r"\s*\(((?:Ctrl|Maj|Shift|Alt|Échap|Suppr|Entrée|F\d{1,2})[^()]*)\)")


def bulle_html(texte: str) -> str:
    """Infobulle en texte simple → HTML lisible aux couleurs du thème."""
    t = _theme
    lignes = texte.strip().split("\n")
    titre = lignes[0]
    raccourci = ""
    m = _RACCOURCI.search(titre)
    if m:
        titre = (titre[:m.start()] + titre[m.end():]).strip()
        touches = "<span style='color:{0}'>+</span>".format(t.get("texte3", "#888")).join(
            f"<span style='color:{t.get('accent', '#2dd4bf')}; font-weight:700'>{html.escape(k)}</span>"
            for k in m.group(1).split("+"))
        raccourci = f"&nbsp;&nbsp;&nbsp;{touches}"
    h = (f"<div style='white-space:pre'><span style='color:{t.get('texte', '#ddd')}; font-weight:600'>"
         f"{html.escape(titre)}</span>{raccourci}</div>")
    for l in lignes[1:]:
        if l.strip():
            h += f"<div style='margin-top:3px; color:{t.get('texte2', '#aaa')}'>{html.escape(l)}</div>"
    return h


class BullesLisibles(QObject):
    """Remplace les infobulles en texte brut par leur version mise en forme (les bulles HTML restent telles quelles)."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.ToolTip and isinstance(obj, QWidget):
            texte = obj.toolTip()
            if texte and not texte.lstrip().startswith("<") and _theme:
                QToolTip.showText(ev.globalPos(), bulle_html(texte), obj, QRect(), obj.toolTipDuration())
                return True
        return False


class DefilementDoux(QObject):
    """Molette de souris : le contenu glisse jusqu'à sa nouvelle position au lieu de sauter.

    Les pavés tactiles (déjà fluides) et l'éditeur de code (défilement par lignes) ne sont pas touchés ;
    Ctrl/Maj + molette gardent leur rôle habituel (zoom, défilement horizontal).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.anims: dict[int, Anim] = {}

    def eventFilter(self, obj, ev):
        if ev.type() != QEvent.Type.Wheel or not actives() or not ev.pixelDelta().isNull() \
                or ev.modifiers() != Qt.KeyboardModifier.NoModifier or not ev.angleDelta().y():
            return False
        zone = obj.parentWidget() if isinstance(obj, QWidget) else None
        if not isinstance(zone, QAbstractScrollArea) or obj is not zone.viewport() or isinstance(zone, QPlainTextEdit):
            return False
        barre = zone.verticalScrollBar()
        if barre.maximum() <= barre.minimum():
            return False
        pas = -ev.angleDelta().y() / 120 * QApplication.wheelScrollLines() * max(1, barre.singleStep())
        anim = self.anims.get(id(barre))
        en_cours = anim is not None and shiboken6.isValid(anim) and anim.en_cours
        depart = barre.value()
        cible = (anim.arrivee if en_cours else depart) + pas
        cible = max(barre.minimum(), min(barre.maximum(), cible))
        if en_cours:
            anim.stop()
            anim.deleteLater()
        if cible != depart:
            cle = id(barre)
            a = Anim(barre, duree(230), lambda v, b=barre: b.setValue(round(v)), lambda: self.anims.pop(cle, None),
                     depart=depart, arrivee=cible)
            self.anims[cle] = a
            a.start()
        ev.accept()
        return True


def installer(app: QApplication):
    """À appeler une fois au démarrage."""
    app.setStyle(StyleReactif("Fusion"))
    app._survol = AnimateurSurvol(app)
    app._fenetres = AnimateurFenetres(app)
    app._defilement = DefilementDoux(app)
    app._bulles = BullesLisibles(app)
    app.installEventFilter(app._bulles)
    app.installEventFilter(app._survol)
    app.installEventFilter(app._fenetres)
    app.installEventFilter(app._defilement)

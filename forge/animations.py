"""Animations courtes et réactions au survol, pour une interface fluide et douce pour les yeux.

Trois niveaux (Affichage > Apparence) : complètes, réduites (plus courtes), désactivées.
Toutes les durées passent par duree() : rien ne bloque l'interface, tout reste interruptible.
"""
import math
import time

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QObject, QPersistentModelIndex, QPoint, QPointF,
                            QPropertyAnimation, QRect, QRectF, QTimer, QVariantAnimation, Qt)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QDialog, QGraphicsOpacityEffect, QLabel, QProxyStyle, QPushButton,
                               QStackedWidget, QStyle, QTabBar, QTabWidget, QToolButton, QWidget)

NIVEAUX = {"completes": ("Complètes", 1.0), "reduites": ("Réduites", 0.5), "aucune": ("Désactivées", 0.0)}
PROFILS = {"onde": "Onde (impact sur l'eau)", "glisse": "Glissé", "balayage": "Balayage lumineux",
           "zoom": "Zoom doux", "fondu": "Fondu"}
AMPLITUDES = {"discrete": ("Discrète", 0.6), "normale": ("Normale", 1.0), "forte": ("Forte", 1.5)}
_facteur = 1.0
_profil = "onde"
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
        _profil = profil if profil in PROFILS else "onde"
    if amplitude is not None:
        _amplitude = AMPLITUDES.get(amplitude, AMPLITUDES["normale"])[1]
    if ondes_clic is not None:
        _ondes_clic = bool(ondes_clic)


def definir_theme(theme: dict):
    _theme.clear()
    _theme.update(theme)


def actives() -> bool:
    return _facteur > 0


def duree(ms: int) -> int:
    return int(ms * _facteur)


# --------------------------------------------------------------------------
# Fondus
# --------------------------------------------------------------------------
def fondu_entree(widget: QWidget, ms=140):
    """Fait apparaître un widget (fenêtre : opacité ; widget enfant : effet d'opacité)."""
    d = duree(ms)
    if d <= 0:
        return
    if widget.isWindow():
        widget.setWindowOpacity(0.0)
        anim = QPropertyAnimation(widget, b"windowOpacity", widget)
    else:
        effet = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effet)
        anim = QPropertyAnimation(effet, b"opacity", widget)
        anim.finished.connect(lambda: widget.setGraphicsEffect(None))  # rendu net une fois fini
    anim.setDuration(d)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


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
        self.profil = profil or _profil
        self.setGeometry(zone)
        w, h = zone.width(), zone.height()
        self.diag = math.hypot(w, h)
        self.origine = QPointF(origine) if origine is not None else QPointF(w / 2, h / 2)
        o = self.origine
        self.rayon_max = max(math.hypot(o.x() - x, o.y() - y) for x in (0, w) for y in (0, h))
        if self.profil == "onde":  # un peu plus long sur une grande fenêtre, mais toujours vif
            ms = int(ms * min(1.45, 1.0 + self.diag / 5200))
        self.raise_()
        self.show()
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=max(1, ms))
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic if self.profil != "onde" else QEasingCurve.Type.OutQuart)
        self.anim.valueChanged.connect(self._pas)
        self.anim.finished.connect(self.deleteLater)
        self.anim.start()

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


class OndeClic(QWidget):
    """Petite onde à l'endroit du clic sur un bouton ou un onglet (dans la couleur d'accent du thème)."""

    def __init__(self, cible: QWidget, pos: QPoint):
        super().__init__(cible)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(cible.rect())
        self.pos_ = QPointF(pos)
        self.rmax = max(math.hypot(pos.x() - x, pos.y() - y) for x in (0, self.width()) for y in (0, self.height()))
        self.clair = cible.objectName() == "primaire" or (isinstance(cible, QPushButton) and cible.isDefault())
        self.t = 0.0
        self.show()
        self.raise_()
        a = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=max(1, duree(int(380 * min(1.3, _amplitude)))))
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.valueChanged.connect(self._pas)
        a.finished.connect(self.deleteLater)
        a.start()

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
        c.setAlphaF(0.30 * (1 - self.t) * min(1.0, _amplitude))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        r = self.rmax * (0.25 + 0.75 * self.t)
        p.drawEllipse(self.pos_, r, r)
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


def transition(hote: QWidget, changer, sens: int = 1, zone: QRect | None = None, ms: int = 260):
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


def apparition(w: QWidget, ms: int = 220):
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
        d = duree(240)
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
        self.anim = QPropertyAnimation(self, b"geometry", self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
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
        self.anim.stop()
        d = duree(220)
        if anime and d > 0 and self.geometry().width() > 0:
            self.anim.setDuration(d)
            self.anim.setStartValue(self.geometry())
            self.anim.setEndValue(cible)
            self.anim.start()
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
        self.anims: dict[int, QVariantAnimation] = {}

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
        depart = anim.currentValue() if anim and anim.state() == QAbstractAnimation.State.Running else (0.0 if entree else 1.0)
        if anim:
            anim.stop()
        anim = QVariantAnimation(w)
        anim.setStartValue(float(depart))
        anim.setEndValue(1.0 if entree else 0.0)
        anim.setDuration(duree(120 if entree else 180))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def pas(v, w=w):
            try:
                w.setProperty("_survol", True)
                w.setStyleSheet(f"{prop}: {_melange(repos, survol, float(v))};")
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

        anim.valueChanged.connect(pas)
        anim.finished.connect(fin)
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
        return False

    @staticmethod
    def _entree(fen: QDialog):
        d = duree(200)
        if d <= 0:
            return
        fen.setWindowOpacity(0.0)
        arrivee = fen.pos()
        anim = QVariantAnimation(fen, startValue=0.0, endValue=1.0, duration=d)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def pas(v, fen=fen, arrivee=arrivee):
            try:
                fen.setWindowOpacity(float(v))
                fen.move(arrivee + QPoint(0, round(12 * (1 - float(v)))))
            except RuntimeError:
                pass

        anim.valueChanged.connect(pas)
        QTimer.singleShot(0, lambda: (pas(0.0), anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)))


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
        self.minuteur = QTimer(self, interval=16, timeout=self._pas)
        vue.setMouseTracking(True)
        vue.entered.connect(self._entree)
        vue.viewport().installEventFilter(self)

    def _entree(self, index):
        self.cible = QPersistentModelIndex(index)
        self.niveaux.setdefault(self.cible, 0.0)
        self.minuteur.start()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Leave:
            self.cible = None
            self.minuteur.start()
        return False

    def _pas(self):
        d = duree(120)
        pas = 1.0 if d <= 0 else 16 / d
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
        self.anim = QPropertyAnimation(self.effet, b"opacity", self)
        self.anim.finished.connect(self._fin_anim)
        self.minuteur = QTimer(self, singleShot=True, timeout=self._disparaitre)

    def montrer(self, texte: str, ms=1600):
        self.setText(texte)
        self.adjustSize()
        p = self.parentWidget()
        self.move(p.width() - self.width() - 24, p.height() - self.height() - 24)
        self.raise_()
        depart = self.effet.opacity() if self.isVisible() else 0.0
        self.show()
        self.anim.stop()
        self.anim.setDuration(max(1, duree(140)))
        self.anim.setStartValue(depart)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.minuteur.start(ms)

    def _disparaitre(self):
        self.anim.stop()
        self.anim.setDuration(max(1, duree(260)))
        self.anim.setStartValue(self.effet.opacity())
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _fin_anim(self):
        if self.effet.opacity() == 0.0:
            self.hide()


def installer(app: QApplication):
    """À appeler une fois au démarrage."""
    app.setStyle(StyleReactif("Fusion"))
    app._survol = AnimateurSurvol(app)
    app._fenetres = AnimateurFenetres(app)
    app.installEventFilter(app._survol)
    app.installEventFilter(app._fenetres)

"""Animations courtes et réactions au survol, pour une interface fluide et douce pour les yeux.

Trois niveaux (Affichage > Apparence) : complètes, réduites (plus courtes), désactivées.
Toutes les durées passent par duree() : rien ne bloque l'interface, tout reste interruptible.
"""
from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QObject, QPersistentModelIndex, QPoint,
                            QPropertyAnimation, QRect, QRectF, QTimer, QVariantAnimation, Qt)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QGraphicsOpacityEffect, QLabel, QProxyStyle, QPushButton,
                               QStackedWidget, QStyle, QTabBar, QTabWidget, QToolButton, QWidget)

NIVEAUX = {"completes": ("Complètes", 1.0), "reduites": ("Réduites", 0.5), "aucune": ("Désactivées", 0.0)}
_facteur = 1.0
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
    """Voile posé sur la zone qui change : l'ancienne vue glisse et s'efface, la nouvelle arrive.
    On anime des images (aucun effet sur les vrais widgets) : fluide même pour l'éditeur."""
    GLISSE = 26

    def __init__(self, hote: QWidget, zone: QRect, ancien: QPixmap | None, nouveau: QPixmap, sens: int, ms: int):
        super().__init__(hote)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setObjectName("_transition")
        self.ancien, self.nouveau, self.sens, self.p = ancien, nouveau, sens, 0.0
        self.setGeometry(zone)
        self.raise_()
        self.show()
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=ms)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._pas)
        self.anim.finished.connect(self.deleteLater)
        self.anim.start()

    def _pas(self, v):
        self.p = float(v)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(_theme.get("fond", "#101418")))
        d = self.GLISSE * self.sens
        if self.ancien is not None:
            p.setOpacity(max(0.0, 1.0 - self.p * 1.6))  # l'ancienne vue part vite
            p.drawPixmap(QPoint(round(-d * self.p), 0), self.ancien)
        p.setOpacity(self.p)
        p.drawPixmap(QPoint(round(d * (1 - self.p)), 0), self.nouveau)
        if 0 < self.p < 1 and _theme.get("accent"):  # fin trait d'accent qui balaie la zone
            c = QColor(_theme["accent"])
            c.setAlphaF(0.55 * (1 - self.p))
            p.setOpacity(1.0)
            p.fillRect(QRectF(0, 0, self.width() * self.p, 2), c)
        p.end()


def _retirer_transitions(hote: QWidget):
    for t in hote.findChildren(_Transition):
        t.hide()
        t.deleteLater()


def _image(w: QWidget, zone: QRect | None = None) -> QPixmap:
    return w.grab(zone) if zone is not None else w.grab()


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
    _Transition(hote, zone, ancien, nouveau, sens, d)


def apparition(w: QWidget, ms: int = 220):
    """Fait monter un widget depuis la couleur de fond du thème (panneau qui s'ouvre)."""
    d = duree(ms)
    hote = w.parentWidget()
    if d <= 0 or hote is None or not w.isVisible() or w.width() < 8:
        return
    _retirer_transitions(hote)
    _Transition(hote, w.geometry(), None, w.grab(), 1, d)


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
        _Transition(tw, pile.geometry(), ancien, tw.widget(i).grab(), 1 if i > avant else -1, d)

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
        t = ev.type()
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

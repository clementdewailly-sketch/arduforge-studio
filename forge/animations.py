"""Animations courtes et réactions au survol, pour une interface fluide et douce pour les yeux.

Trois niveaux (Affichage > Apparence) : complètes, réduites (plus courtes), désactivées.
Toutes les durées passent par duree() : rien ne bloque l'interface, tout reste interruptible.
"""
from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QEvent, QObject, QPersistentModelIndex,
                            QPropertyAnimation, QTimer, QVariantAnimation, Qt)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QDialog, QGraphicsOpacityEffect, QLabel, QProxyStyle, QPushButton,
                               QStyle, QToolButton, QWidget)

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
    """Fondu d'entrée des boîtes de dialogue."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Show and isinstance(obj, QDialog) and not obj.property("_fondu"):
            obj.setProperty("_fondu", True)
            fondu_entree(obj, 130)
        return False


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

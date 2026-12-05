"""App iPhone ArduForge : web-app installable sur l'écran d'accueil, en LECTURE SEULE.

- Servie par le PC (même Wi-Fi), protégée par un jeton secret stable (révocable).
- Manifest + icône : « Partager > Sur l'écran d'accueil » dans Safari crée une vraie icône,
  qui ouvre l'app en plein écran, sans barre Safari.
- Aucune écriture possible à distance : seules des requêtes GET sur une liste blanche de fichiers.
"""
import datetime
import html
import io
import json
import secrets
import socket
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter

from .bibliotheque import lister_modules
from .completion import couleurs_symboles
from .explorer import BADGES, EXT_H, EXT_SRC, fichier_associe, role, stats
from .project import ErreurProjet, Projet, lister_projets, nom_valide
from .surlignage import lignes_html

PORT = 8765


def ip_locale() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # aucun paquet n'est envoyé
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def nom_reseau() -> str:
    return socket.gethostname().split(".")[0] + ".local"


def icone_png(t: dict, taille: int) -> bytes:
    """Icône de l'app : dégradé de l'accent, « </> » au centre."""
    img = QImage(taille, taille, QImage.Format.Format_ARGB32)
    img.fill(QColor(t["fond"]))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, taille, taille)
    g.setColorAt(0, QColor(t["accent"]).lighter(115))
    g.setColorAt(1, QColor(t["accent"]).darker(125))
    p.setBrush(g)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRect(0, 0, taille, taille)
    f = QFont()
    f.setPixelSize(int(taille * 0.36))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(t["accent_texte"]))
    p.drawText(QRectF(0, -taille * 0.04, taille, taille), Qt.AlignmentFlag.AlignCenter, "</>")
    f.setPixelSize(int(taille * 0.11))
    p.setFont(f)
    p.drawText(QRectF(0, taille * 0.62, taille, taille * 0.2), Qt.AlignmentFlag.AlignCenter, "ArduForge")
    p.end()
    tampon = QByteArray()
    buf = QBuffer(tampon)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(tampon)


def _quand(iso: str) -> str:
    try:
        d = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    return f"aujourd'hui {d:%H:%M}" if d.date() == datetime.date.today() else f"le {d:%d/%m à %H:%M}"


CSS = """
:root{--fond:$fond;--surface:$surface;--surface2:$surface2;--bordure:$bordure;--texte:$texte;--texte2:$texte2;
--texte3:$texte3;--accent:$accent;--accent-texte:$accent_texte;--editeur:$editeur;--ok:$succes;--ko:$erreur}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--fond);color:var(--texte);font:16px/1.45 -apple-system,system-ui,sans-serif;
padding-bottom:env(safe-area-inset-bottom)}
a{color:inherit;text-decoration:none}
header{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--fond) 88%,transparent);
backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--bordure);
padding:calc(env(safe-area-inset-top) + 10px) 16px 10px;display:flex;align-items:center;gap:10px}
header h1{font-size:17px;margin:0;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.btn{color:var(--accent);font-size:16px;padding:6px 4px;white-space:nowrap}
main{padding:14px 14px 30px;max-width:900px;margin:0 auto}
.grand{font-size:30px;font-weight:800;margin:6px 2px 14px;letter-spacing:-.5px}
.carte{display:block;background:var(--surface);border:1px solid var(--bordure);border-radius:16px;
padding:14px 16px;margin-bottom:10px}
.carte:active{background:var(--surface2)}
.titre{font-weight:700;font-size:17px}
.desc{color:var(--texte2);font-size:14px;margin-top:2px}
.meta{color:var(--texte3);font-size:12.5px;margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.puce{background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--accent);border-radius:20px;
padding:2px 9px;font-size:12px;font-weight:600}
.ok{color:var(--ok)}.ko{color:var(--ko)}
.section{color:var(--texte3);font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.6px;
margin:20px 4px 8px;display:flex;justify-content:space-between}
.ligne{display:flex;gap:12px;align-items:center;padding:11px 14px;background:var(--surface);
border-bottom:1px solid var(--bordure)}
.groupe{border-radius:14px;overflow:hidden;border:1px solid var(--bordure)}
.groupe .ligne:last-child{border-bottom:none}
.ligne:active{background:var(--surface2)}
.badge{min-width:38px;text-align:center;border-radius:7px;padding:3px 5px;font-size:11px;font-weight:800}
.nom{font-weight:600}.role{color:var(--texte2);font-size:13px}
.chevron{margin-left:auto;color:var(--texte3)}
.notes{white-space:pre-wrap;background:var(--surface);border:1px solid var(--bordure);border-radius:14px;
padding:12px 14px;font-size:15px}
.info{background:var(--surface);border:1px solid var(--bordure);border-radius:14px;padding:12px 14px;
color:var(--texte2);font-size:14px}
.code{background:var(--editeur);border:1px solid var(--bordure);border-radius:14px;overflow-x:auto;
font:12.5px/1.6 ui-monospace,Menlo,monospace;padding:10px 0;-webkit-text-size-adjust:none}
.code table{border-collapse:collapse}.code td{padding:0 12px 0 0;white-space:pre;vertical-align:top}
.code td.n{color:var(--texte3);text-align:right;padding:0 12px 0 12px;user-select:none;-webkit-user-select:none}
.vide{color:var(--texte2);text-align:center;padding:40px 10px}
.actions{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 0}
.action{display:flex;align-items:center;justify-content:center;gap:6px;background:var(--surface);
border:1px solid var(--bordure);border-radius:12px;padding:11px 8px;font-size:14px;font-weight:600;color:var(--accent)}
.action:active{background:var(--surface2)}
.action.large{grid-column:1/-1}
.aide{color:var(--texte3);font-size:12px;margin:-4px 4px 10px}
"""


class ServeurPartage:
    def __init__(self, racine_fn, jeton: str, port=PORT):
        self.racine_fn = racine_fn
        self.jeton = jeton
        self.port = port
        self.theme: dict = {}
        self._icones: dict[int, bytes] = {}
        self._serveur = None

    @property
    def actif(self):
        return self._serveur is not None

    def url(self, par_nom=False):
        hote = nom_reseau() if par_nom else ip_locale()
        return f"http://{hote}:{self.port}/?t={self.jeton}"

    def definir_theme(self, t):
        """À appeler depuis l'interface (les icônes sont dessinées avec Qt dans ce fil)."""
        self.theme = t
        self._icones = {n: icone_png(t, n) for n in (180, 512)}

    @staticmethod
    def nouveau_jeton() -> str:
        return secrets.token_urlsafe(18)

    def demarrer(self):
        if self._serveur:
            return
        partage = self

        class Gestion(BaseHTTPRequestHandler):
            server_version = "ArduForge"
            sys_version = ""

            def log_message(self, *a):
                pass

            def _envoyer(self, code, data, type_="text/html; charset=utf-8", cache="no-store", fichier=None):
                if isinstance(data, str):
                    data = data.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", type_)
                if fichier:  # téléchargement : iOS ouvre l'aperçu avec le bouton Partager
                    self.send_header("Content-Disposition", f'attachment; filename="{fichier}"')
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", cache)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; manifest-src 'self'")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                u = urlparse(self.path)
                if u.path in ("/icone-180.png", "/icone-512.png"):  # icônes publiques, sans données
                    return self._envoyer(200, partage._icones.get(int(u.path[7:10]), b""), "image/png",
                                         "max-age=86400")
                t = parse_qs(u.query).get("t", [""])[0]
                if not partage.jeton or not secrets.compare_digest(t, partage.jeton):
                    return self._envoyer(403, partage._page("Accès refusé",
                                         "<div class=vide>Lien invalide ou révoqué.<br>Rescanne le QR code "
                                         "depuis ArduForge Studio.</div>", "", ""))
                try:
                    if u.path == "/manifest.webmanifest":
                        return self._envoyer(200, partage._manifest(), "application/manifest+json")
                    params = parse_qs(u.query)
                    rep = partage._router(unquote(u.path), t, {k: v[0] for k, v in params.items()})
                    if isinstance(rep, tuple):  # (données, type, nom de fichier ou None)
                        return self._envoyer(200, rep[0], rep[1], fichier=rep[2])
                    self._envoyer(200, rep)
                except (ErreurProjet, FileNotFoundError, ValueError, KeyError):
                    self._envoyer(404, partage._page("Introuvable", "<div class=vide>Rien ici.</div>", f"/?t={t}", t))

        self._serveur = ThreadingHTTPServer(("0.0.0.0", self.port), Gestion)
        threading.Thread(target=self._serveur.serve_forever, daemon=True).start()

    def arreter(self):
        if self._serveur:
            self._serveur.shutdown()
            self._serveur.server_close()
            self._serveur = None

    # --- gabarit -----------------------------------------------------------
    def _manifest(self):
        t = self.theme
        return json.dumps({
            "name": "ArduForge", "short_name": "ArduForge", "lang": "fr",
            "start_url": f"/?t={self.jeton}", "scope": "/", "display": "standalone",
            "background_color": t["fond"], "theme_color": t["fond"],
            "icons": [{"src": "/icone-180.png", "sizes": "180x180", "type": "image/png"},
                      {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png"}],
        }, ensure_ascii=False)

    def _page(self, titre, corps, retour, t, actualiser=True):
        th = self.theme
        css = CSS
        for cle in sorted(th, key=len, reverse=True):  # couleurs validées #rrggbb par theme.nettoyer
            if isinstance(th[cle], str) and th[cle].startswith("#"):
                css = css.replace(f"${cle}", th[cle])
        gauche = f'<a class=btn href="{retour}">‹ Retour</a>' if retour else ""
        droite = '<a class=btn href="">↻</a>' if actualiser else ""
        q = f"?t={t}" if t else ""
        return (f"<!doctype html><html lang=fr><head><meta charset=utf-8>"
                f"<meta name=viewport content='width=device-width,initial-scale=1,viewport-fit=cover'>"
                f"<meta name=apple-mobile-web-app-capable content=yes>"
                f"<meta name=mobile-web-app-capable content=yes>"
                f"<meta name=apple-mobile-web-app-title content=ArduForge>"
                f"<meta name=apple-mobile-web-app-status-bar-style content=black-translucent>"
                f"<meta name=theme-color content='{th['fond']}'>"
                f"<link rel=apple-touch-icon href=/icone-180.png>"
                f"<link rel=manifest href='/manifest.webmanifest{q}'>"
                f"<title>{html.escape(titre)}</title><style>{css}</style></head><body>"
                f"<header>{gauche}<h1>{html.escape(titre)}</h1>{droite}</header><main>{corps}</main></body></html>")

    def _badge(self, ext):
        texte, cle = BADGES.get(ext, (ext.lstrip(".").upper(), "texte2"))
        c = self.theme.get(cle, self.theme["texte2"])
        return f'<span class=badge style="color:{c};background:{c}2e">{texte}</span>'

    # --- pages -------------------------------------------------------------
    # Un « conteneur » = un projet (/p/<nom>) ou un module de la bibliothèque (/m/<nom>).
    def _conteneur(self, genre, nom):
        if not nom_valide(nom):
            raise ValueError
        racine = Path(self.racine_fn())
        if genre == "p":
            projet = Projet(racine / nom)
            return projet, {f.relative_to(projet.chemin).as_posix(): f for f in projet.fichiers()}
        module = next((m for m in lister_modules(racine) if m.nom == nom), None)
        if module is None:
            raise ValueError
        return module, {f.name: f for f in module.fichiers()}

    def _router(self, chemin, t, params=None):
        params = params or {}
        q = f"?t={t}"
        morceaux = [m for m in chemin.split("/") if m]
        if not morceaux:
            return self._accueil(q, t)
        if morceaux[0] not in ("p", "m") or len(morceaux) < 2:
            raise ValueError
        genre, nom = morceaux[0], morceaux[1]
        objet, fichiers = self._conteneur(genre, nom)
        base = f"/{genre}/{quote(nom)}"
        if len(morceaux) == 2:
            return self._projet(objet, fichiers, q, t) if genre == "p" else self._module(objet, fichiers, q, t)
        if morceaux[2:] == ["zip"]:
            return self._zip(nom, fichiers)
        rel = "/".join(morceaux[3:])
        if morceaux[2] != "f" or rel not in fichiers:  # seule la liste blanche est servie
            raise ValueError
        f = fichiers[rel]
        if params.get("dl") == "1":
            return f.read_bytes(), "text/plain; charset=utf-8", f.name
        if params.get("brut") == "1":
            return f.read_bytes(), "text/plain; charset=utf-8", None
        return self._fichier(objet if genre == "p" else None, f, rel, fichiers, base, q, t)

    def _zip(self, nom, fichiers):
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            for rel, f in fichiers.items():
                z.write(f, f"{nom}/{rel}")
        return tampon.getvalue(), "application/zip", f"{nom}.zip"

    def _accueil(self, q, t):
        cartes = []
        for p in lister_projets(self.racine_fn()):
            n = len(p.fichiers())
            m = p.meta
            etat = ""
            if m.get("dernier_televersement"):
                etat = f'<span class=ok>↑ téléversé {_quand(m["dernier_televersement"].get("date"))}</span>'
            elif m.get("derniere_compilation"):
                dc = m["derniere_compilation"]
                etat = (f'<span class={"ok" if dc.get("ok") else "ko"}>'
                        f'{"✓ compilé" if dc.get("ok") else "✗ erreur de compilation"} {_quand(dc.get("date"))}</span>')
            carte = f'<span class=puce>{html.escape(m.get("fqbn") or "carte ?")}</span>'
            cartes.append(
                f'<a class=carte href="/p/{quote(p.nom)}{q}"><div class=titre>{html.escape(p.nom)}</div>'
                f'<div class=desc>{html.escape(m.get("description", "")) or "&nbsp;"}</div>'
                f'<div class=meta>{carte}<span>{n} fichier{"s" if n > 1 else ""}</span>{etat}</div></a>')
        modules = []
        for mo in lister_modules(self.racine_fn()):
            badges = "".join(self._badge(f.suffix) for f in mo.fichiers())
            modules.append(
                f'<a class=ligne href="/m/{quote(mo.nom)}{q}"><div><div class=nom>{html.escape(mo.nom)} &nbsp;{badges}</div>'
                f'<div class=role>{html.escape(mo.meta.get("description", "")) or "Module de ta bibliothèque"}</div>'
                f'</div><span class=chevron>›</span></a>')
        corps = (f"<div class=grand>Mes projets</div>"
                 + ("".join(cartes) or "<div class=vide>Aucun projet pour l'instant.</div>")
                 + f'<div class=section><span>Ma bibliothèque de modules</span><span>{len(modules)}</span></div>'
                 + (f'<div class=groupe>{"".join(modules)}</div>' if modules
                    else "<div class=info>Aucun module : crée-en depuis l'Accueil d'ArduForge sur le PC.</div>"))
        return self._page("ArduForge", corps, "", t)

    def _ligne(self, base, f, rel, q, sous):
        return (f'<a class=ligne href="{base}/f/{quote(rel)}{q}">{self._badge(f.suffix)}'
                f'<div><div class=nom>{html.escape(rel)}</div><div class=role>{html.escape(sous)}</div></div>'
                f'<span class=chevron>›</span></a>')

    @staticmethod
    def _role_simple(f):
        return "En-tête (déclarations)" if f.suffix in EXT_H else "Implémentation (code)" if f.suffix in EXT_SRC \
            else "Programme"

    def _projet(self, projet, fichiers, q, t):
        m = projet.meta
        base = f"/p/{quote(projet.nom)}"
        liste = list(fichiers.items())
        inos = [(r, f) for r, f in liste if f.suffix == ".ino"]
        modules = sorted(((r, f) for r, f in liste if f.suffix != ".ino" and fichier_associe(f)),
                         key=lambda rf: (rf[1].with_suffix("").as_posix().lower(), rf[1].suffix not in EXT_H))
        autres = [(r, f) for r, f in liste if f.suffix != ".ino" and not fichier_associe(f)]

        infos = [f'<span class=puce>{html.escape(m.get("fqbn") or "carte non choisie")}</span>']
        if m.get("port"):
            infos.append(html.escape(m["port"]))
        etat = []
        if m.get("derniere_compilation"):
            dc = m["derniere_compilation"]
            etat.append(f'<div class={"ok" if dc.get("ok") else "ko"}>{"✓ Compilation réussie" if dc.get("ok") else "✗ Échec de compilation"} '
                        f'{_quand(dc.get("date"))}</div>')
        if m.get("dernier_televersement"):
            etat.append(f'<div class=ok>↑ Téléversé {_quand(m["dernier_televersement"].get("date"))} '
                        f'sur {html.escape(m["dernier_televersement"].get("port", ""))}</div>')
        corps = [f'<div class=grand>{html.escape(projet.nom)}</div>',
                 f'<div class=info>{html.escape(m.get("description", "")) or "Pas de description."}'
                 f'<div class=meta>{"".join(infos)}</div>{"".join(etat) and "<div style=margin-top:8px>" + "".join(etat) + "</div>"}</div>',
                 f'<div class=actions><a class="action large" href="{base}/zip{q}">⇪ Partager tout le projet (.zip)</a></div>']
        if m.get("notes"):
            corps += ['<div class=section>Notes</div>', f'<div class=notes>{html.escape(m["notes"])}</div>']
        for titre, groupe in (("Programme", inos), ("Modules", modules), ("Autres fichiers", autres)):
            if groupe:
                corps.append(f'<div class=section><span>{titre}</span><span>{len(groupe)}</span></div>'
                             f'<div class=groupe>{"".join(self._ligne(base, f, r, q, role(projet, f)[0]) for r, f in groupe)}</div>')
        return self._page(projet.nom, "".join(corps), "/" + q, t)

    def _module(self, module, fichiers, q, t):
        base = f"/m/{quote(module.nom)}"
        entete = module.entete
        utilise = [p.nom for p in lister_projets(self.racine_fn())
                   if entete and any(f.name == entete.name for f in p.fichiers())]
        corps = [f'<div class=grand>{html.escape(module.nom)}</div>',
                 f'<div class=info>{html.escape(module.meta.get("description", "")) or "Module de ta bibliothèque."}'
                 f'<div class=meta><span class=puce>bibliothèque</span>'
                 + (f'<span>utilisé dans : {html.escape(", ".join(utilise))}</span>' if utilise else "<span>pas encore utilisé</span>")
                 + "</div></div>",
                 f'<div class=actions><a class="action large" href="{base}/zip{q}">⇪ Partager le module (.zip)</a></div>',
                 f'<div class=section><span>Fichiers</span><span>{len(fichiers)}</span></div>'
                 f'<div class=groupe>{"".join(self._ligne(base, f, r, q, self._role_simple(f)) for r, f in fichiers.items())}</div>']
        return self._page(module.nom, "".join(corps), "/" + q, t)

    def _fichier(self, projet, f, rel, fichiers, base, q, t):
        texte = f.read_text(encoding="utf-8", errors="replace")
        symboles = couleurs_symboles([x.read_text(encoding="utf-8", errors="replace") for x in fichiers.values()])
        lignes = lignes_html(texte, self.theme, symboles)
        code = "".join(f"<tr><td class=n>{i}</td><td>{l}</td></tr>" for i, l in enumerate(lignes, 1))
        court, long_ = role(projet, f) if projet else (self._role_simple(f), "Module de ta bibliothèque")
        paire = fichier_associe(f)
        lien = ""
        if paire:
            rp = (Path(rel).parent / paire.name).as_posix() if "/" in rel else paire.name
            lien = (f'<div class=groupe style="margin-top:12px">'
                    f'{self._ligne(base, paire, rp, q, "Fichier associé")}</div>')
        url = f"{base}/f/{quote(rel)}{q}"
        mail = ""
        if len(texte) < 6000:  # au-delà, les applis Mail tronquent : on propose le fichier
            mailto = f"mailto:?subject={quote(f.name)}&body={quote(texte)}"
            mail = f'<a class=action href="{html.escape(mailto, quote=True)}">✉ Envoyer par e-mail</a>'
        partage = (f'<div class=actions><a class=action href="{url}&amp;dl=1">⇪ Partager le fichier</a>'
                   f'<a class=action href="{url}&amp;brut=1">⧉ Texte brut</a>{mail}</div>'
                   f'<div class=aide>« Partager » ouvre l\'aperçu iOS : bouton Partager pour AirDrop, Messages, Notes… '
                   f'« Texte brut » : touche longue → Tout sélectionner → Copier.</div>')
        corps = (f'<div class=info style="margin-bottom:12px">{self._badge(f.suffix)}&nbsp; <b>{html.escape(court)}</b>'
                 f'<div class=role style="margin-top:4px">{html.escape(long_)}</div>'
                 f'<div class=meta>{html.escape(stats(f))}</div></div>{partage}'
                 f'<div class=code><table>{code}</table></div>{lien}')
        retour = base + q
        return self._page(rel, corps, retour, t)

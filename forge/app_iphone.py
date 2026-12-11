"""App iPhone hors ligne : petite web app servie en HTTPS par le PC.

Elle télécharge tous les projets et modules quand le PC est joignable, les garde sur le téléphone et reste
lisible PC éteint, jusqu'à la prochaine actualisation. Lecture seule : aucune requête d'écriture n'existe.
"""
import datetime
import json
from pathlib import Path

from . import __version__
from .bibliotheque import lister_modules
from .broches import nom_carte
from .completion import couleurs_symboles
from .explorer import BADGES, EXT_H, EXT_SRC, fichier_associe, role
from .project import lister_projets
from .surlignage import lignes_html

COULEURS = ("fond", "surface", "surface2", "bordure", "texte", "texte2", "texte3", "accent", "accent_texte",
            "editeur", "num", "succes", "erreur")


def _quand(iso: str) -> str:
    try:
        d = datetime.datetime.fromisoformat(iso)
        return d.strftime("%d/%m %H:%M")
    except (TypeError, ValueError):
        return ""


def _badge(ext, t):
    texte, cle = BADGES.get(ext, (ext.lstrip(".").upper(), "texte2"))
    return {"texte": texte, "couleur": t.get(cle, t["texte2"])}


def _fichiers(fichiers: dict[str, Path], t, projet=None) -> list[dict]:
    textes = {r: f.read_text(encoding="utf-8", errors="replace") for r, f in fichiers.items()}
    symboles = couleurs_symboles(list(textes.values()))
    res = []
    for r, f in fichiers.items():
        if f.suffix == ".ino":
            groupe = "Programme"
        elif f.suffix in EXT_H or fichier_associe(f):
            groupe = "Modules"
        else:
            groupe = "Autres fichiers"
        sous = role(projet, f)[0] if projet else ("En-tête (déclarations)" if f.suffix in EXT_H else
                                                  "Implémentation (code)" if f.suffix in EXT_SRC else "Programme")
        res.append({"rel": r, "groupe": groupe, "role": sous, "badge": _badge(f.suffix, t),
                    "lignes": lignes_html(textes[r], t, symboles)})
    return res


def _circuit(p) -> tuple[str, list]:
    """Résumé du circuit (composants et liaisons) et liste du matériel, pour câbler téléphone en main."""
    from . import circuit as C
    try:
        a = C.analyser_projet(p)
        if not a:
            return "", []
        graves = [r.texte for r in a["remarques"] if r.niveau == "grave"]
        resume = C.texte(a["circuit"], a["lecture"], a["cc"]) + "".join(f"\n⚠ {g}" for g in graves)
        return resume, [list(x) for x in C.materiel(a["circuit"], a["lecture"], a["cc"])]
    except Exception:  # le résumé ne doit jamais empêcher l'app de se mettre à jour
        return "", []


def donnees(racine, t: dict) -> dict:
    projets = []
    for p in lister_projets(racine):
        m = p.meta
        etat = ""
        if m.get("dernier_televersement"):
            etat = f"↑ Téléversé le {_quand(m['dernier_televersement'].get('date'))}"
        elif m.get("derniere_compilation"):
            dc = m["derniere_compilation"]
            etat = ("✓ Compilé" if dc.get("ok") else "✗ Erreur de compilation") + f" le {_quand(dc.get('date'))}"
        resume, materiel = _circuit(p)
        projets.append({"nom": p.nom, "description": m.get("description", ""),
                        "carte": nom_carte(m.get("fqbn", "")), "notes": m.get("notes", ""), "etat": etat,
                        "circuit": resume, "materiel": materiel,
                        "fichiers": _fichiers({f.relative_to(p.chemin).as_posix(): f for f in p.fichiers()}, t, p)})
    modules = []
    for mo in lister_modules(racine):
        modules.append({"nom": mo.nom, "description": mo.meta.get("description", ""),
                        "fichiers": _fichiers({f.name: f for f in mo.fichiers()}, t)})
    return {"version": __version__, "genere": datetime.datetime.now().isoformat(timespec="seconds"),
            "theme": {k: t[k] for k in COULEURS if k in t}, "projets": projets, "modules": modules}


def manifest(jeton: str, t: dict) -> str:
    return json.dumps({
        "name": "Cuivre Studio", "short_name": "Cuivre", "lang": "fr", "id": "/app/",
        "start_url": f"/app/?t={jeton}", "scope": "/app/", "display": "standalone",
        "background_color": t["fond"], "theme_color": t["fond"],
        "icons": [{"src": "/icone-180.png", "sizes": "180x180", "type": "image/png"},
                  {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png"}],
    }, ensure_ascii=False)


def page(css: str, t: dict, jeton: str) -> str:
    return f"""<!doctype html><html lang=fr><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name=apple-mobile-web-app-capable content=yes><meta name=mobile-web-app-capable content=yes>
<meta name=apple-mobile-web-app-title content=Cuivre>
<meta name=apple-mobile-web-app-status-bar-style content=black-translucent>
<meta name=theme-color content="{t['fond']}">
<link rel=apple-touch-icon href=/icone-180.png>
<link rel=manifest href="/app/manifest.webmanifest?t={jeton}">
<title>Cuivre Studio</title><style id=style>{css}
.etat{{font-size:13px;color:{t['texte2']};margin:-4px 0 14px}} .etat b{{color:{t['accent']}}}
.hors{{color:#f59e0b}} input.cherche{{width:100%;box-sizing:border-box;padding:11px 14px;border-radius:12px;
border:1px solid {t['bordure']};background:{t['surface']};color:{t['texte']};font-size:16px;margin-bottom:14px}}
button.btn{{background:none;border:0;font:inherit;cursor:pointer}}
</style></head><body><header><a class=btn id=retour href="#">‹ Retour</a><h1 id=titre>Cuivre Studio</h1>
<button class=btn id=actu title="Actualiser">↻</button></header><main id=contenu>
<div class=vide>Chargement…</div></main><script src="/app/app.js"></script></body></html>"""


APP_JS = r"""'use strict';
// Cuivre Studio — app iPhone hors ligne (lecture seule). Données gardées dans le téléphone (localStorage).
const CLE = 'cuivre_donnees', CLE_JETON = 'cuivre_jeton';
const params = new URLSearchParams(location.search);
if (params.get('t')) { try { localStorage.setItem(CLE_JETON, params.get('t')); } catch (e) {} }
const jeton = params.get('t') || localStorage.getItem(CLE_JETON) || '';
let donnees = null, horsLigne = false, filtre = '';
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const enc = encodeURIComponent;

function charger() {
  try { donnees = JSON.parse(localStorage.getItem(CLE) || 'null'); } catch (e) { donnees = null; }
}
function appliquerTheme() {
  if (!donnees || !donnees.theme) return;
  document.querySelector('meta[name=theme-color]').content = donnees.theme.fond;
}
async function actualiser(manuel) {
  $('#actu').textContent = '…';
  const ctrl = new AbortController(); const minuterie = setTimeout(() => ctrl.abort(), 6000);
  try {
    const r = await fetch('/api/donnees?t=' + enc(jeton), {cache: 'no-store', signal: ctrl.signal});
    if (r.status === 403) throw new Error('jeton');
    if (!r.ok) throw new Error('http');
    const d = await r.json();
    try { localStorage.setItem(CLE, JSON.stringify(d)); }
    catch (e) { alert("Pas assez de place sur l'iPhone pour garder tous les projets : seule la consultation en ligne marchera."); }
    donnees = d; horsLigne = false;
  } catch (e) {
    horsLigne = true;
    if (manuel) {
      alert(e.message === 'jeton' ? 'Lien révoqué : rescanne le QR code depuis Cuivre Studio sur le PC.'
                                  : "Le PC n'est pas joignable. Tu consultes la dernière copie enregistrée.");
    }
  } finally { clearTimeout(minuterie); $('#actu').textContent = '↻'; }
  appliquerTheme(); afficher();
}
function ligneEtat() {
  if (!donnees) return '';
  const d = new Date(donnees.genere);
  const quand = d.toLocaleDateString('fr-FR', {day: '2-digit', month: '2-digit'}) + ' à ' +
                d.toLocaleTimeString('fr-FR', {hour: '2-digit', minute: '2-digit'});
  return horsLigne ? `<div class="etat hors">● Hors ligne · copie du ${quand}</div>`
                   : `<div class=etat>● À jour · <b>${quand}</b></div>`;
}
function badge(b) { return `<span class=badge style="color:${esc(b.couleur)};background:${esc(b.couleur)}2e">${esc(b.texte)}</span>`; }

function vueAccueil() {
  $('#titre').textContent = 'Cuivre Studio'; $('#retour').style.visibility = 'hidden';
  if (!donnees) return `<div class=vide>Aucune copie enregistrée pour l'instant.<br>Ouvre l'app une fois avec le PC allumé, sur le même réseau.</div>`;
  const f = filtre.toLowerCase();
  const projets = donnees.projets.filter(p => !f || (p.nom + ' ' + p.description).toLowerCase().includes(f));
  const modules = donnees.modules.filter(m => !f || (m.nom + ' ' + m.description).toLowerCase().includes(f));
  let h = ligneEtat() + `<input class=cherche id=cherche placeholder="Rechercher" value="${esc(filtre)}">`;
  h += '<div class=grand>Mes projets</div>';
  h += projets.map(p => `<a class=carte href="#p/${enc(p.nom)}"><div class=titre>${esc(p.nom)}</div>
      <div class=desc>${esc(p.description) || '&nbsp;'}</div><div class=meta><span class=puce>${esc(p.carte || 'carte ?')}</span>
      <span>${p.fichiers.length} fichier${p.fichiers.length > 1 ? 's' : ''}</span>${p.etat ? `<span>${esc(p.etat)}</span>` : ''}</div></a>`).join('')
       || '<div class=vide>Aucun projet.</div>';
  h += `<div class=section><span>Ma bibliothèque de modules</span><span>${modules.length}</span></div>`;
  h += modules.length ? '<div class=groupe>' + modules.map(m => `<a class=ligne href="#m/${enc(m.nom)}"><div>
      <div class=nom>${esc(m.nom)} &nbsp;${m.fichiers.map(x => badge(x.badge)).join('')}</div>
      <div class=role>${esc(m.description) || 'Module de ta bibliothèque'}</div></div><span class=chevron>›</span></a>`).join('') + '</div>'
      : '<div class=info>Aucun module.</div>';
  return h;
}
function trouver(genre, nom) { return (genre === 'p' ? donnees.projets : donnees.modules).find(x => x.nom === nom); }
function vueConteneur(genre, nom) {
  const o = trouver(genre, nom); if (!o) return '<div class=vide>Introuvable.</div>';
  $('#titre').textContent = o.nom; $('#retour').style.visibility = 'visible'; $('#retour').href = '#';
  let h = ligneEtat() + `<div class=grand>${esc(o.nom)}</div><div class=info>${esc(o.description) || 'Pas de description.'}`;
  if (genre === 'p') h += `<div class=meta><span class=puce>${esc(o.carte || 'carte non choisie')}</span>${o.etat ? `<span>${esc(o.etat)}</span>` : ''}</div>`;
  h += '</div>';
  if (o.circuit) h += `<div class=section>Circuit</div><div class=notes>${esc(o.circuit)}</div>`;
  if (o.materiel && o.materiel.length) {
    h += `<div class=section><span>Matériel</span><span>${o.materiel.length}</span></div><div class=groupe>` +
      o.materiel.map(m => `<div class=ligne><span class=qte>${esc(m[0])}×</span><div><div class=nom>${esc(m[1])}</div>
      ${m[2] ? `<div class=role>${esc(m[2])}</div>` : ''}</div></div>`).join('') +
      '</div><div class=actions style="grid-template-columns:1fr"><a class=action href="#" id=copierMat>⧉ Copier la liste</a></div>';
  }
  if (o.notes) h += `<div class=section>Notes</div><div class=notes>${esc(o.notes)}</div>`;
  for (const g of ['Programme', 'Modules', 'Autres fichiers']) {
    const fs = o.fichiers.filter(x => x.groupe === g); if (!fs.length) continue;
    h += `<div class=section><span>${g}</span><span>${fs.length}</span></div><div class=groupe>` +
      fs.map(x => `<a class=ligne href="#${genre}/${enc(o.nom)}/${enc(x.rel)}">${badge(x.badge)}<div><div class=nom>${esc(x.rel)}</div>
      <div class=role>${esc(x.role)}</div></div><span class=chevron>›</span></a>`).join('') + '</div>';
  }
  return h;
}
function vueFichier(genre, nom, rel) {
  const o = trouver(genre, nom); const x = o && o.fichiers.find(f => f.rel === rel);
  if (!x) return '<div class=vide>Introuvable.</div>';
  $('#titre').textContent = rel; $('#retour').style.visibility = 'visible'; $('#retour').href = `#${genre}/${enc(nom)}`;
  // les lignes sont déjà colorées et échappées par le PC
  const code = x.lignes.map((l, i) => `<tr><td class=n>${i + 1}</td><td>${l}</td></tr>`).join('');
  return `<div class=info style="margin-bottom:12px">${badge(x.badge)}&nbsp; <b>${esc(x.role)}</b></div>
    <div class=actions><a class=action href="#" id=partager>⇪ Partager</a><a class=action href="#" id=copier>⧉ Copier</a></div>
    <div class=code><table id=code>${code}</table></div>`;
}
function texteFichier() {
  return [...document.querySelectorAll('#code tr td:last-child')].map(td => td.textContent).join('\n');
}
function afficher() {
  const morceaux = decodeURIComponent(location.hash.slice(1)).split('/');
  let h;
  if (!morceaux[0] || !donnees) h = vueAccueil();
  else if (morceaux.length === 2) h = vueConteneur(morceaux[0], morceaux[1]);
  else h = vueFichier(morceaux[0], morceaux[1], morceaux.slice(2).join('/'));
  $('#contenu').innerHTML = h;
  const c = $('#cherche');
  if (c) c.addEventListener('input', () => { filtre = c.value; const p = c.selectionStart; afficher(); const n = $('#cherche'); n.focus(); n.setSelectionRange(p, p); });
  const p = $('#partager');
  if (p) p.addEventListener('click', async (e) => { e.preventDefault();
    try { await navigator.share({title: $('#titre').textContent, text: texteFichier()}); } catch (err) {} });
  const cm = $('#copierMat');
  if (cm) cm.addEventListener('click', async (e) => { e.preventDefault();
    const o = trouver('p', morceaux[1]);
    const txt = o.materiel.map(m => `${m[0]} × ${m[1]}${m[2] ? ' — ' + m[2] : ''}`).join('\n');
    try { await navigator.clipboard.writeText(txt); cm.textContent = '✓ Copiée'; } catch (err) {} });
  const cp = $('#copier');
  if (cp) cp.addEventListener('click', async (e) => { e.preventDefault();
    try { await navigator.clipboard.writeText(texteFichier()); cp.textContent = '✓ Copié'; } catch (err) {} });
}
window.addEventListener('hashchange', () => { afficher(); window.scrollTo(0, 0); });
$('#actu').addEventListener('click', () => actualiser(true));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/app/sw.js', {scope: '/app/'}).catch(() => {});
charger(); appliquerTheme(); afficher(); actualiser(false);
"""

SW_JS = r"""// Garde l'app (pas les données) pour l'ouvrir PC éteint. Les données sont dans localStorage.
const CACHE = 'cuivre-app-VERSION';
const COQUILLE = ['/app/', '/app/app.js', '/icone-180.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(COQUILLE)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks =>
  Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (u.pathname.startsWith('/api/')) return;  // données : toujours le réseau
  const cle = u.pathname === '/app/' || u.pathname === '/app/index.html' ? '/app/' : u.pathname;
  // copie locale d'abord (ouverture instantanée, même hors réseau), mise à jour en arrière-plan
  const reseau = fetch(e.request).then(r => {
    if (r.ok && COQUILLE.includes(cle)) { const copie = r.clone(); caches.open(CACHE).then(c => c.put(cle, copie)); }
    return r;
  });
  e.respondWith(caches.match(cle).then(c => c || reseau));
  e.waitUntil(reseau.catch(() => {}));
});
"""


def service_worker() -> str:
    return SW_JS.replace("VERSION", __version__)

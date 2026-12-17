"""Pilotage d'arduino-cli (outil officiel) via QProcess, sans shell."""
import json
import re
import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

URL_ESP32 = "https://espressif.github.io/arduino-esp32/package_esp32_index.json"
URL_ESP8266 = "https://arduino.esp8266.com/stable/package_esp8266com_index.json"


def trouver_cli(chemin_config: str = "") -> str:
    if chemin_config and Path(chemin_config).is_file():
        return chemin_config
    return shutil.which("arduino-cli") or ""


def analyser_board_list(texte: str) -> list[dict]:
    """Retourne [{port, label, protocole, cartes:[{name,fqbn}]}] (formats CLI 0.x et 1.x)."""
    try:
        data = json.loads(texte)
    except json.JSONDecodeError:
        return []
    ports = data.get("detected_ports", []) if isinstance(data, dict) else data
    res = []
    for item in ports or []:
        port = item.get("port") or item  # 1.x : {"port": {...}} / 0.x : à plat
        adresse = port.get("address", "")
        if not adresse:
            continue
        res.append({
            "port": adresse,
            "label": port.get("protocol_label") or port.get("label", ""),
            "protocole": port.get("protocol", "serial"),
            "cartes": [{"name": b.get("name", "?"), "fqbn": b.get("fqbn", "")}
                       for b in (item.get("matching_boards") or item.get("boards") or [])],
        })
    return res


def analyser_listall(texte: str) -> list[dict]:
    try:
        data = json.loads(texte)
    except json.JSONDecodeError:
        return []
    cartes = data.get("boards", []) if isinstance(data, dict) else []
    return sorted(({"name": b.get("name", "?"), "fqbn": b.get("fqbn", "")}
                   for b in cartes if b.get("fqbn")), key=lambda b: b["name"].lower())


class ArduinoCli(QObject):
    """Exécute une commande arduino-cli à la fois (évite deux accès simultanés à la carte)."""

    sortie = Signal(str, str)  # texte, type : "out" | "err" | "info"
    occupe = Signal(bool)

    DELAIS = {"upload": 180_000, "compile": 600_000, "core": 900_000, "lib": 600_000}

    def __init__(self, chemin_exe_fn, urls_fn, parent=None):
        super().__init__(parent)
        self._exe = chemin_exe_fn
        self._urls = urls_fn
        self._proc: QProcess | None = None

    @property
    def est_occupe(self) -> bool:
        return self._proc is not None

    def disponible(self) -> bool:
        return bool(self._exe())

    def lancer(self, args: list[str], fin=None, diffuser=True, delai_ms=60_000):
        """fin(ok: bool, stdout: str) est appelé à la fin."""
        exe = self._exe()
        if not exe:
            self.sortie.emit("arduino-cli introuvable. Configure-le dans Outils > Paramètres.", "err")
            if fin:
                fin(False, "")
            return False
        if self._proc is not None:
            self.sortie.emit("Une opération est déjà en cours, patiente.", "err")
            return False

        urls = self._urls()
        args = list(args) + (["--additional-urls", ",".join(urls)] if urls else [])
        proc = QProcess(self)
        self._proc = proc
        tampon = []

        def lire_out():
            try:
                txt = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
            except RuntimeError:  # processus déjà détruit (fermeture de l'appli)
                return
            tampon.append(txt)
            if diffuser and txt:
                self.sortie.emit(txt, "out")

        def lire_err():
            try:
                txt = bytes(proc.readAllStandardError()).decode("utf-8", "replace")
            except RuntimeError:
                return
            if txt:
                self.sortie.emit(txt, "err")

        minuteur = QTimer(proc)
        minuteur.setSingleShot(True)

        def trop_long():
            self.sortie.emit("Délai dépassé : opération arrêtée.", "err")
            proc.kill()

        def termine(code, statut):
            minuteur.stop()
            lire_out()
            lire_err()
            ok = statut == QProcess.ExitStatus.NormalExit and code == 0
            self._proc = None
            try:
                self.occupe.emit(False)
                proc.deleteLater()
                if fin:
                    fin(ok, "".join(tampon))
            except RuntimeError:  # appli en cours de fermeture : plus rien à mettre à jour
                pass

        def erreur(err):
            if err == QProcess.ProcessError.FailedToStart:
                self.sortie.emit(f"Impossible de lancer {exe}", "err")
                termine(-1, QProcess.ExitStatus.CrashExit)

        proc.readyReadStandardOutput.connect(lire_out)
        proc.readyReadStandardError.connect(lire_err)
        proc.finished.connect(termine)
        proc.errorOccurred.connect(erreur)
        minuteur.timeout.connect(trop_long)

        self.occupe.emit(True)
        if diffuser:
            self.sortie.emit("$ arduino-cli " + " ".join(args), "info")
        proc.start(exe, args)  # pas de shell : arguments passés tels quels
        minuteur.start(delai_ms)
        return True

    def arreter(self):
        if self._proc is not None:
            self._proc.kill()
            self._proc.waitForFinished(3000)

    # --- commandes prêtes à l'emploi --------------------------------------
    def lister_ports(self, fin):
        self.lancer(["board", "list", "--format", "json"],
                    lambda ok, out: fin(analyser_board_list(out) if ok else []), diffuser=False)

    def lister_cartes(self, fin):
        self.lancer(["board", "listall", "--format", "json"],
                    lambda ok, out: fin(analyser_listall(out) if ok else []), diffuser=False)

    def compiler(self, sketch: Path, fqbn: str, dossier_build: Path, fin):
        self.lancer(["compile", "--fqbn", fqbn, "--warnings", "default",
                     "--output-dir", str(dossier_build), str(sketch)],
                    fin, delai_ms=self.DELAIS["compile"])

    def televerser(self, sketch: Path, fqbn: str, port: str, dossier_build: Path, fin):
        # --input-dir : on envoie EXACTEMENT le binaire qui vient d'être vérifié
        # --verify    : relecture de la mémoire après écriture
        self.lancer(["upload", "--fqbn", fqbn, "--port", port, "--verify",
                     "--input-dir", str(dossier_build), str(sketch)],
                    fin, delai_ms=self.DELAIS["upload"])

    def installer_core(self, core: str, fin):
        def apres_index(ok, _):
            if not ok:
                fin(False, "")
                return
            self.lancer(["core", "install", core], fin, delai_ms=self.DELAIS["core"])
        self.lancer(["core", "update-index"], apres_index, delai_ms=self.DELAIS["core"])

    def installer_lib(self, nom: str, fin):
        self.lancer(["lib", "install", nom], fin, delai_ms=self.DELAIS["lib"])


_POURCENT = re.compile(r"(\d{1,3})\s?%")


class Avancement:
    """Étape et pourcentage d'un téléversement, lus au fil de la sortie (avrdude, esptool, bossac).

    avrdude dessine 50 « # » par barre (Writing puis Reading = vérification) ; esptool écrit « (45 %) ».
    """

    def __init__(self):
        self.etape, self.fraction = "Envoi", None
        self._barre, self._dieses = "", 0

    def lire(self, texte: str):
        for m in re.finditer(r"Writing\s*\||Reading\s*\||Erasing|Writing at 0x|Hash of data verified|"
                             r"Verify|#+|\d{1,3}\s?%", texte):
            x = m.group()
            if x.startswith("Writing") and x.endswith("|"):
                self.etape, self._barre, self._dieses, self.fraction = "Écriture", "w", 0, 0.0
            elif x.startswith("Reading"):
                if self.etape == "Écriture":
                    self.etape, self._barre, self._dieses = "Vérification", "r", 0
                else:
                    self._barre = ""  # lecture de la signature avant l'écriture
            elif x == "Erasing":
                self.etape = "Effacement"
            elif x == "Writing at 0x":
                self.etape = "Écriture"
            elif x.startswith(("Hash", "Verify")):
                self.etape = "Vérification"
            elif x.startswith("#"):
                if self._barre == "w":
                    self._dieses += len(x)
                    self.fraction = min(1.0, self._dieses / 50)
            elif self.etape == "Écriture":
                self.fraction = min(1.0, int(_POURCENT.match(x).group(1)) / 100)

    def texte(self) -> str:
        if self.etape == "Écriture" and self.fraction is not None:
            return f"Téléversement · écriture {round(self.fraction * 100)} %"
        return f"Téléversement · {self.etape.lower()}…"


def memoire(sortie: str) -> dict:
    """Occupation mémoire lue dans la sortie de compilation (anglais ou français).

    {"flash": (utilisé, maximum), "ram": (utilisé, maximum)} ; une clé manque si la carte ne la donne pas.
    """
    res = {}
    for ligne in sortie.splitlines():
        bas = ligne.lower()
        nombres = [int(n) for n in re.findall(r"\d+", ligne.replace("\u202f", "").replace("\xa0", ""))]
        if len(nombres) < 3 or not re.search(r"maxim", bas):
            continue
        if re.search(r"dynamic|dynamique|global", bas):
            res["ram"] = (nombres[0], nombres[-1])
        elif re.search(r"program|programme|stockage|sketch uses|croquis", bas):
            res["flash"] = (nombres[0], nombres[-1])
    return {k: v for k, v in res.items() if v[1] > 0}

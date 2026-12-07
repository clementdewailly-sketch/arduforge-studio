"""Certificat local pour l'app iPhone hors ligne.

iOS ne laisse une web app fonctionner hors ligne qu'en HTTPS reconnu. Le PC crée donc sa propre autorité
de certification (une seule fois), que l'on installe sur l'iPhone. Elle est BRIDÉE (Name Constraints,
extension critique, respectée par iOS) : elle ne peut certifier que des adresses de réseau local
(10.x, 172.16-31.x, 192.168.x, 100.64-127.x pour Tailscale, noms en .local). Elle ne peut donc pas servir à
intercepter les autres sites de l'iPhone. Sa clé privée reste sur le PC, dans le coffre de Windows.
"""
import base64
import datetime
import hashlib
import ipaddress
import socket
import uuid
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

SERVICE = "ArduForge Studio"  # même coffre que la clé API (nom interne conservé)
COMPTE = "ca_iphone_cle"
RESEAUX = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16"]


def _dossier() -> Path:
    from PySide6.QtCore import QStandardPaths
    d = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _lire_cle() -> str:
    try:
        import keyring
        return keyring.get_password(SERVICE, COMPTE) or ""
    except Exception:
        return ""


def _ecrire_cle(pem: str) -> bool:
    try:
        import keyring
        keyring.set_password(SERVICE, COMPTE, pem)
        return True
    except Exception:
        return False


def autorite():
    """(certificat, clé) de l'autorité du PC ; créée au premier appel."""
    f = _dossier() / "certificat-iphone.pem"
    pem_cle = _lire_cle()
    if f.is_file() and pem_cle:
        try:
            cert = x509.load_pem_x509_certificate(f.read_bytes())
            cle = serialization.load_pem_private_key(pem_cle.encode(), password=None)
            if cert.not_valid_after_utc > datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30):
                return cert, cle
        except (ValueError, TypeError):
            pass
    cle = ec.generate_private_key(ec.SECP256R1())
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Cuivre Studio — {socket.gethostname()[:30]}"),
                     x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Cuivre Studio (réseau local)")])
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    permis = [x509.IPAddress(ipaddress.ip_network(r)) for r in RESEAUX] + [x509.DNSName("local")]
    cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - datetime.timedelta(hours=1))
            .not_valid_after(maintenant + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                                         key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.NameConstraints(permitted_subtrees=permis, excluded_subtrees=None), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cle.public_key()), critical=False)
            .sign(cle, hashes.SHA256()))
    pem = cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    if not _ecrire_cle(pem):
        raise OSError("Impossible de ranger la clé du certificat dans le coffre de Windows.")
    f.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert, cle


def adresses_locales() -> list[str]:
    res = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            res.add(info[4][0])
    except OSError:
        pass
    try:  # adresse utilisée pour sortir (la plus fiable)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        res.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    reseaux = [ipaddress.ip_network(r) for r in RESEAUX]
    return sorted(a for a in res if any(ipaddress.ip_address(a) in r for r in reseaux))


def certificat_serveur(ca_cert, ca_cle) -> tuple[bytes, bytes]:
    """Certificat du serveur de l'iPhone pour les adresses actuelles du PC (PEM cert, PEM clé)."""
    cle = ec.generate_private_key(ec.SECP256R1())
    hote = socket.gethostname().split(".")[0][:60]
    noms = [x509.DNSName(f"{hote}.local".lower())] + [x509.IPAddress(ipaddress.ip_address(a))
                                                      for a in adresses_locales()]
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"{hote}.local")]))
            .issuer_name(ca_cert.subject).public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - datetime.timedelta(hours=1))
            .not_valid_after(maintenant + datetime.timedelta(days=397))  # limite acceptée par iOS
            .add_extension(x509.SubjectAlternativeName(noms), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cle.public_key()), critical=False)
            .sign(ca_cle, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM),
            cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()))


def empreinte(cert) -> str:
    """Empreinte SHA-256 lisible, à comparer avec celle affichée par l'iPhone."""
    h = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest().upper()
    return " ".join(h[i:i + 2] for i in range(0, 16, 2)) + " …"


def profil_ios(cert) -> bytes:
    """Profil de configuration (.mobileconfig) qui installe le certificat sur l'iPhone."""
    der = cert.public_bytes(serialization.Encoding.DER)
    graine = hashlib.sha256(der).digest()
    u1, u2 = str(uuid.UUID(bytes=graine[:16])).upper(), str(uuid.UUID(bytes=graine[16:])).upper()
    b64 = base64.encodebytes(der).decode()
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>PayloadContent</key><array><dict>
    <key>PayloadCertificateFileName</key><string>cuivre-studio.cer</string>
    <key>PayloadContent</key><data>
{b64}</data>
    <key>PayloadDescription</key><string>Certificat du PC, limité aux adresses de réseau local.</string>
    <key>PayloadDisplayName</key><string>Cuivre Studio (réseau local)</string>
    <key>PayloadIdentifier</key><string>com.cuivrestudio.ca.{u2}</string>
    <key>PayloadType</key><string>com.apple.security.root</string>
    <key>PayloadUUID</key><string>{u2}</string>
    <key>PayloadVersion</key><integer>1</integer>
  </dict></array>
  <key>PayloadDescription</key><string>Permet à l'app Cuivre Studio de garder tes projets sur l'iPhone et de les lire hors ligne. Ce certificat ne vaut que pour les adresses de ton réseau local.</string>
  <key>PayloadDisplayName</key><string>Cuivre Studio — accès hors ligne</string>
  <key>PayloadIdentifier</key><string>com.cuivrestudio.profil.{u1}</string>
  <key>PayloadRemovalDisallowed</key><false/>
  <key>PayloadType</key><string>Configuration</string>
  <key>PayloadUUID</key><string>{u1}</string>
  <key>PayloadVersion</key><integer>1</integer>
</dict></plist>
""".encode("utf-8")

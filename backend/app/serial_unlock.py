"""Déverrouillage par commande AT normalisée (3GPP TS 27.007, AT+CLCK).
Ce module ne devine, ne génère ni ne contourne aucun code : il transmet le code
officiel déjà obtenu auprès de l'opérateur, sur le port série/AT du modem.
Fonctionne avec tout appareil qui expose un port AT (la plupart des clés USB et
des MiFi raccordés en USB) ; les MiFi accessibles uniquement en Wi-Fi/web, sans
port AT exposé, ne sont pas pris en charge par cette méthode."""
import re
import time

import serial
import serial.tools.list_ports

FACILITIES = {
    "reseau": "PN",       # verrou opérateur (NCK)
    "sous_reseau": "PU",  # verrou sous-réseau (NSCK)
    "fournisseur": "PP",  # verrou SP (SPCK)
    "corporate": "PC",    # verrou corporate (CCK)
}
CODE_RE = re.compile(r"^[0-9]{4,16}$")


def ports() -> list[dict]:
    return [{"port": p.device, "description": p.description}
            for p in serial.tools.list_ports.comports() if p.vid is not None]


def _at(conn, cmd: str, timeout: float = 5) -> str:
    conn.reset_input_buffer()
    conn.write((cmd + "\r\n").encode())
    end, buf = time.time() + timeout, b""
    while time.time() < end:
        buf += conn.read(conn.in_waiting or 1)
        if b"OK" in buf or b"ERROR" in buf:
            break
    return buf.decode(errors="ignore")


def remaining_attempts(conn) -> int | None:
    m = re.search(r"(\d+)", _at(conn, "AT+CPINR"))
    return int(m.group(1)) if m else None


def unlock(port: str, code: str, facility: str, open_serial=serial.Serial) -> dict:
    if facility not in FACILITIES:
        raise ValueError("Type de verrou inconnu.")
    if not CODE_RE.match(code):
        raise ValueError("Le code doit être numérique (4 à 16 chiffres), tel que fourni par l'opérateur.")
    with open_serial(port, baudrate=115200, timeout=2) as conn:
        if "OK" not in _at(conn, "AT"):
            raise RuntimeError("Le modem ne répond pas sur ce port.")
        avant = remaining_attempts(conn)
        if avant is not None and avant <= 1:
            raise RuntimeError(
                f"Seulement {avant} essai(s) restant(s) : un code incorrect peut bloquer l'appareil "
                "définitivement. Faites confirmer le code par l'opérateur avant de continuer.")
        reponse = _at(conn, f'AT+CLCK="{FACILITIES[facility]}",0,"{code}"', timeout=15)
        return {
            "reussi": "OK" in reponse and "ERROR" not in reponse,
            "reponse_modem": reponse.strip(),
            "essais_avant": avant,
            "essais_apres": remaining_attempts(conn),
        }

"""Vérifie, SIM insérée, que l'appareil s'enregistre sur son réseau (AT+CREG,
AT+COPS, AT+CSQ — commandes normalisées 3GPP TS 27.007). Sert à confirmer qu'un
déverrouillage a réussi avec une carte d'un autre opérateur, avant revente.
Aucune donnée de la carte SIM (numéro, IMSI) n'est lue ni stockée."""
import re
import time

import serial

REG_OK = {"1", "5"}  # 1 = enregistré sur le réseau nominal, 5 = en itinérance


def _at(conn, cmd: str, timeout: float = 5) -> str:
    conn.reset_input_buffer()
    conn.write((cmd + "\r\n").encode())
    end, buf = time.time() + timeout, b""
    while time.time() < end:
        buf += conn.read(conn.in_waiting or 1)
        if b"OK" in buf or b"ERROR" in buf:
            break
    return buf.decode(errors="ignore")


def test(port: str, open_serial=serial.Serial) -> dict:
    with open_serial(port, baudrate=115200, timeout=2) as conn:
        if "OK" not in _at(conn, "AT"):
            raise RuntimeError("Le modem ne répond pas sur ce port.")
        stat_m = re.search(r"\+CREG:\s*\d,\s*(\d)", _at(conn, "AT+CREG?"))
        oper_m = re.search(r'\+COPS:\s*\d,\d,"([^"]+)"', _at(conn, "AT+COPS?"))
        signal_m = re.search(r"\+CSQ:\s*(\d+)", _at(conn, "AT+CSQ"))
        stat = stat_m.group(1) if stat_m else None
        return {
            "enregistre": stat in REG_OK,
            "statut_brut": stat,
            "operateur": oper_m.group(1) if oper_m else None,
            "signal_rssi": int(signal_m.group(1)) if signal_m else None,
        }

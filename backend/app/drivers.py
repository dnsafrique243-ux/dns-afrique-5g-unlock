"""Pilotes en LECTURE SEULE. Aucun envoi de code, aucune écriture sur le routeur."""
import httpx
from defusedxml import ElementTree as ET

LOCK_UNKNOWN = "inconnu"


def _xml(text: str) -> dict:
    root = ET.fromstring(text)
    if root.tag == "error":
        return {"_error": root.findtext("code", "?")}
    return {c.tag: (c.text or "").strip() for c in root}


class Huawei:
    name = "Huawei HiLink"

    async def read(self, http: httpx.AsyncClient, base: str) -> dict | None:
        r = await http.get(f"{base}/api/webserver/SesTokInfo")
        if r.status_code != 200 or "<SesInfo>" not in r.text:
            return None
        tok = _xml(r.text)
        headers = {"Cookie": tok.get("SesInfo", ""),
                   "__RequestVerificationToken": tok.get("TokInfo", "")}
        errors: list[str] = []

        async def get(path: str) -> dict:
            try:
                data = _xml((await http.get(base + path, headers=headers)).text)
            except (httpx.HTTPError, ET.ParseError):
                errors.append(f"{path} : réponse illisible")
                return {}
            if "_error" in data:
                errors.append(f"{path} : refusé (code {data['_error']})")
                return {}
            return data

        basic = await get("/api/device/basic_information")
        info = await get("/api/device/information")
        plmn = await get("/api/net/current-plmn")
        lock = await get("/api/pin/simlock")

        apn = []
        try:
            xml = (await http.get(base + "/api/dialup/profiles", headers=headers)).text
            for pr in ET.fromstring(xml).iter("Profile"):
                # Identifiants et mots de passe APN volontairement ignorés.
                apn.append({"nom": pr.findtext("Name"), "apn": pr.findtext("ApnName")})
        except (httpx.HTTPError, ET.ParseError):
            errors.append("Profils APN illisibles")

        enabled = lock.get("SimLockEnable")
        return {
            "fabricant": "Huawei",
            "modele": info.get("DeviceName") or basic.get("devicename"),
            "firmware": info.get("SoftwareVersion"),
            "materiel": info.get("HardwareVersion"),
            "operateur": plmn.get("FullName"),
            "code_reseau": plmn.get("Numeric"),
            "verrou_sim": {"1": "verrouillé", "0": "non verrouillé"}.get(enabled, LOCK_UNKNOWN),
            "essais_restants": lock.get("SimLockRemainTimes"),
            "apn": apn,
            "avertissements": errors,
        }


class Zte:
    name = "ZTE goform"
    FIELDS = ("modem_main_state,network_provider,network_type,wa_inner_version,"
              "hardware_version,unlock_nck_time")

    async def read(self, http: httpx.AsyncClient, base: str) -> dict | None:
        r = await http.get(
            f"{base}/goform/goform_get_cmd_process",
            params={"isTest": "false", "multi_data": "1", "cmd": self.FIELDS},
            headers={"Referer": f"{base}/index.html"},
        )
        try:
            d = r.json()
        except ValueError:
            return None
        if r.status_code != 200 or not isinstance(d, dict) or "modem_main_state" not in d:
            return None
        state = d.get("modem_main_state", "")
        # Seul l'état "attente NCK" prouve un verrou ; les autres ne prouvent rien.
        lock = "verrouillé" if state == "modem_imsi_waitnck" else LOCK_UNKNOWN
        return {
            "fabricant": "ZTE",
            "modele": None,
            "firmware": d.get("wa_inner_version") or None,
            "materiel": d.get("hardware_version") or None,
            "operateur": d.get("network_provider") or None,
            "code_reseau": None,
            "verrou_sim": lock,
            "essais_restants": d.get("unlock_nck_time") or None,
            "avertissements": [] if state else ["Connexion à l'interface du routeur sans doute requise"],
        }


DRIVERS = [Huawei(), Zte()]

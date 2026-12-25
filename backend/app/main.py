"""Agent local DNS AFRIQUE 5G UNLOCK. Écoute uniquement sur 127.0.0.1."""
import ipaddress
import re
import subprocess
import sys
from pathlib import Path

import secrets
import time

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import network_test, serial_unlock, store
from .drivers import DRIVERS

app = FastAPI(title="DNS AFRIQUE 5G UNLOCK")
# Bloque les attaques par « DNS rebinding » depuis un site web.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

LAN = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def is_lan(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in n for n in LAN)


def parse_gateways(text: str, platform: str) -> list[str]:
    if platform == "win32":
        found = re.findall(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", text, re.M)
    else:
        found = re.findall(r"^default via (\d+\.\d+\.\d+\.\d+)", text, re.M)
    return [ip for ip in dict.fromkeys(found) if is_lan(ip)]


def gateways() -> list[str]:
    cmd = ["route", "print", "-4"] if sys.platform == "win32" else ["ip", "-4", "route"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, errors="ignore", timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parse_gateways(out, sys.platform)


async def identify(ip: str, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    async with httpx.AsyncClient(timeout=5, transport=transport, trust_env=False) as http:
        for driver in DRIVERS:
            try:
                data = await driver.read(http, f"http://{ip}")
            except Exception:  # un pilote défaillant ne doit pas arrêter le scan
                continue
            if data:
                return {"adresse": ip, "pris_en_charge": True, "pilote": driver.name, **data}
    return {"adresse": ip, "pris_en_charge": False}


SESSIONS: dict[str, float] = {}
FAILS: list[float] = []


class Login(BaseModel):
    nom: str = Field(min_length=3, max_length=60)
    mot_de_passe: str = Field(min_length=10, max_length=200)


class Deverrouillage(BaseModel):
    port: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=4, max_length=16)
    type_verrou: str = "reseau"
    confirmation: bool


class TestOperateur(BaseModel):
    port: str = Field(min_length=1, max_length=120)


class Profil(BaseModel):
    modele: str = Field(min_length=1, max_length=80)
    fabricant: str = Field(max_length=80)
    source: str = Field(min_length=3, max_length=300)  # origine de l'information, obligatoire
    notes: str = Field(default="", max_length=2000)


def auth(authorization: str = Header(default="")) -> None:
    if SESSIONS.get(authorization.removeprefix("Bearer "), 0) < time.time():
        raise HTTPException(401, "Connexion requise.")


def session() -> dict:
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = time.time() + 8 * 3600
    return {"jeton": token}


@app.get("/api/etat")
def etat() -> dict:
    return {"configure": store.has_admin()}


@app.post("/api/inscription")
def inscription(x: Login) -> dict:
    if store.has_admin():
        raise HTTPException(409, "Un administrateur existe déjà.")
    store.create_admin(x.nom, x.mot_de_passe)
    return session()


@app.post("/api/connexion")
def connexion(x: Login) -> dict:
    FAILS[:] = [t for t in FAILS if t > time.time() - 300]
    if len(FAILS) >= 5:
        raise HTTPException(429, "Trop d'essais. Réessayez dans 5 minutes.")
    if not store.check(x.nom, x.mot_de_passe):
        FAILS.append(time.time())
        raise HTTPException(401, "Identifiants incorrects.")
    return session()


def analyse(d: dict) -> str:
    if not d["pris_en_charge"]:
        return "Appareil non pris en charge : aucune analyse possible."
    if d["verrou_sim"] == "verrouillé":
        return ("Verrou SIM détecté. Demandez le code NCK officiel à l'opérateur d'origine, avec la preuve "
                "d'achat. Ne devinez pas : les essais sont limités.")
    if d["verrou_sim"] == "non verrouillé":
        return "Aucun verrou SIM signalé. En cas d'absence de connexion, vérifiez l'APN et la couverture."
    return "État du verrou inconnu : insérez la SIM d'un autre opérateur et vérifiez si un code est demandé."


@app.get("/api/scan", dependencies=[Depends(auth)])
async def scan(ip: str | None = None) -> dict:
    if ip and not is_lan(ip):
        raise HTTPException(400, "Seules les adresses du réseau local privé sont autorisées.")
    results = []
    for t in ([ip] if ip else gateways()):
        d = await identify(t)
        d["analyse"] = analyse(d)
        d["fiche"] = next((p for p in store.profiles() if p["modele"] == d.get("modele")), None)
        store.add_history(d)
        results.append(d)
    return {"appareils": results}


@app.get("/api/ports", dependencies=[Depends(auth)])
def ports_disponibles() -> list[dict]:
    return serial_unlock.ports()


@app.post("/api/deverrouiller", dependencies=[Depends(auth)])
def deverrouiller(x: Deverrouillage) -> dict:
    if not x.confirmation:
        raise HTTPException(400, "Confirmation requise : un code incorrect peut bloquer l'appareil définitivement.")
    try:
        resultat = serial_unlock.unlock(x.port, x.code, x.type_verrou)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        store.add_history({"adresse": x.port, "pris_en_charge": True, "action": "deverrouillage_refuse", "erreur": str(e)})
        raise HTTPException(409, str(e))
    store.add_history({"adresse": x.port, "pris_en_charge": True, "action": "deverrouillage", **resultat})
    return resultat


@app.post("/api/test-operateur", dependencies=[Depends(auth)])
def test_operateur(x: TestOperateur) -> dict:
    try:
        resultat = network_test.test(x.port)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    store.add_history({"adresse": x.port, "pris_en_charge": True, "action": "test_operateur", **resultat})
    return resultat


@app.get("/api/historique", dependencies=[Depends(auth)])
def historique() -> list[dict]:
    return store.history()


@app.get("/api/profils", dependencies=[Depends(auth)])
def profils() -> list[dict]:
    return store.profiles()


@app.post("/api/profils", dependencies=[Depends(auth)])
def importer(items: list[Profil]) -> dict:
    return {"importes": store.import_profiles([p.model_dump() for p in items])}


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True))

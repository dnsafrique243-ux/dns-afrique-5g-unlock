"""Stockage local SQLite : compte administrateur, historique, fiches d'appareils."""
import hashlib, hmac, json, os, secrets, sqlite3, time
from contextlib import contextmanager
from pathlib import Path


def path() -> str:
    return os.environ.get("DNS_DB", str(Path.home() / ".dns_afrique_5g.db"))


@contextmanager
def db():
    con = sqlite3.connect(path())
    try:
        con.executescript(
            "create table if not exists admin(id integer primary key check(id=1), nom text, salt blob, hash blob);"
            "create table if not exists historique(id integer primary key, date integer, resultat text);"
            "create table if not exists profils(modele text primary key, fiche text);")
        with con:
            yield con
    finally:
        con.close()


def _hash(pw: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 600_000)


def has_admin() -> bool:
    with db() as c:
        return c.execute("select 1 from admin").fetchone() is not None


def create_admin(nom: str, pw: str) -> None:
    salt = secrets.token_bytes(16)
    with db() as c:
        c.execute("insert into admin values(1,?,?,?)", (nom, salt, _hash(pw, salt)))


def check(nom: str, pw: str) -> bool:
    with db() as c:
        row = c.execute("select nom,salt,hash from admin").fetchone()
    return bool(row) and row[0] == nom and hmac.compare_digest(row[2], _hash(pw, row[1]))


def add_history(result: dict) -> None:
    with db() as c:
        c.execute("insert into historique(date,resultat) values(?,?)", (int(time.time()), json.dumps(result)))


def history() -> list[dict]:
    with db() as c:
        rows = c.execute("select date,resultat from historique order by id desc limit 100").fetchall()
    return [{"date": d, **json.loads(r)} for d, r in rows]


def import_profiles(items: list[dict]) -> int:
    with db() as c:
        for p in items:
            c.execute("insert or replace into profils values(?,?)", (p["modele"], json.dumps(p)))
    return len(items)


def profiles() -> list[dict]:
    with db() as c:
        return [json.loads(r[0]) for r in c.execute("select fiche from profils order by modele")]

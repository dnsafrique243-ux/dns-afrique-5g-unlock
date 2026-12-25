import asyncio
import httpx
from fastapi.testclient import TestClient
from app.main import app, identify, parse_gateways


def huawei(req):
    pages = {
        "/api/webserver/SesTokInfo": "<response><SesInfo>s</SesInfo><TokInfo>t</TokInfo></response>",
        "/api/device/information": "<response><DeviceName>B535-232</DeviceName></response>",
        "/api/dialup/profiles": "<response><Profiles><Profile><Name>n</Name><ApnName>internet</ApnName><Password>secret</Password></Profile></Profiles></response>",
        "/api/pin/simlock": "<response><SimLockEnable>1</SimLockEnable><SimLockRemainTimes>10</SimLockRemainTimes></response>",
    }
    assert req.method == "GET"
    return httpx.Response(200, text=pages.get(req.url.path, "<error><code>100002</code></error>"))


def zte(req):
    assert req.method == "GET"
    if req.url.path.startswith("/goform"):
        return httpx.Response(200, json={"modem_main_state": "modem_init_complete"})
    return httpx.Response(404)


def run(handler):
    return asyncio.run(identify("192.168.8.1", httpx.MockTransport(handler)))


def test_huawei():
    d = run(huawei)
    assert (d["modele"], d["verrou_sim"], d["essais_restants"]) == ("B535-232", "verrouillé", "10")
    assert d["avertissements"]


def test_zte_ne_conclut_pas():
    assert run(zte)["verrou_sim"] == "inconnu"


def test_non_pris_en_charge():
    assert run(lambda r: httpx.Response(404))["pris_en_charge"] is False


def test_passerelles():
    assert parse_gateways("default via 192.168.8.1 dev wlan0\n", "linux") == ["192.168.8.1"]
    assert parse_gateways("  0.0.0.0  0.0.0.0  192.168.1.1  192.168.1.5  25\n", "win32") == ["192.168.1.1"]


def test_securite():
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/api/scan", params={"ip": "8.8.8.8"}).status_code == 401
    assert c.get("/api/scan", headers={"host": "evil.example"}).status_code == 400


def test_apn_sans_mot_de_passe():
    d = run(huawei)
    assert d["apn"] == [{"nom": "n", "apn": "internet"}]
    assert "secret" not in str(d)


def test_compte_historique_profils(tmp_path, monkeypatch):
    monkeypatch.setenv("DNS_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr("app.main.gateways", lambda: [])
    c = TestClient(app, base_url="http://127.0.0.1")
    cred = {"nom": "admin", "mot_de_passe": "un-long-mot-de-passe"}
    h = {"Authorization": "Bearer " + c.post("/api/inscription", json=cred).json()["jeton"]}
    assert c.post("/api/inscription", json=cred).status_code == 409
    assert c.get("/api/scan", headers=h).json() == {"appareils": []}
    assert c.get("/api/scan", params={"ip": "8.8.8.8"}, headers=h).status_code == 400
    fiche = {"modele": "B535-232", "fabricant": "Huawei", "source": "manuel"}
    assert c.post("/api/profils", json=[fiche], headers=h).json() == {"importes": 1}
    assert c.get("/api/profils", headers=h).json()[0]["modele"] == "B535-232"
    assert c.get("/api/historique", headers=h).status_code == 200
    bad = {**cred, "mot_de_passe": "mauvais-mot-de-passe"}
    codes = [c.post("/api/connexion", json=bad).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


class FakeSerial:
    def __init__(self, script):
        self.script, self.buf, self.in_waiting = script, b"", 0

    def __enter__(self): return self
    def __exit__(self, *a): pass
    def reset_input_buffer(self): pass

    def write(self, data):
        self.buf = self.script.get(data.decode().strip(), b"ERROR\r\n")
        self.in_waiting = len(self.buf)

    def read(self, n):
        chunk, self.buf = self.buf[:n], self.buf[n:]
        self.in_waiting = len(self.buf)
        return chunk


from app import serial_unlock


def test_deverrouillage_reussi():
    script = {"AT": b"OK\r\n", 'AT+CPINR': b"+CPINR: \"SIM PIN\",3\r\nOK\r\n",
              'AT+CLCK="PN",0,"12345678"': b"OK\r\n"}
    r = serial_unlock.unlock("COM3", "12345678", "reseau", open_serial=lambda *a, **k: FakeSerial(script))
    assert r == {"reussi": True, "reponse_modem": "OK", "essais_avant": 3, "essais_apres": 3}


def test_deverrouillage_refuse_si_peu_essais():
    script = {"AT": b"OK\r\n", 'AT+CPINR': b"+CPINR: \"SIM PIN\",1\r\nOK\r\n"}
    try:
        serial_unlock.unlock("COM3", "12345678", "reseau", open_serial=lambda *a, **k: FakeSerial(script))
        assert False
    except RuntimeError as e:
        assert "essai" in str(e)


def test_deverrouillage_code_invalide():
    try:
        serial_unlock.unlock("COM3", "abc", "reseau")
        assert False
    except ValueError:
        pass


def test_api_deverrouiller(tmp_path, monkeypatch):
    monkeypatch.setenv("DNS_DB", str(tmp_path / "t2.db"))
    c = TestClient(app, base_url="http://127.0.0.1")
    h = {"Authorization": "Bearer " + c.post(
        "/api/inscription", json={"nom": "admin2", "mot_de_passe": "un-long-mot-de-passe"}).json()["jeton"]}
    body = {"port": "COM3", "code": "12345678", "type_verrou": "reseau", "confirmation": False}
    assert c.post("/api/deverrouiller", json=body, headers=h).status_code == 400
    monkeypatch.setattr("app.serial_unlock.unlock", lambda *a, **k: {"reussi": True})
    body["confirmation"] = True
    assert c.post("/api/deverrouiller", json=body, headers=h).json() == {"reussi": True}


from app import network_test


def test_operateur_enregistre_itinerance():
    script = {"AT": b"OK\r\n", "AT+CREG?": b"+CREG: 2,5\r\nOK\r\n",
              "AT+COPS?": b'+COPS: 0,0,"Orange NE"\r\nOK\r\n', "AT+CSQ": b"+CSQ: 22,99\r\nOK\r\n"}
    r = network_test.test("COM3", open_serial=lambda *a, **k: FakeSerial(script))
    assert r == {"enregistre": True, "statut_brut": "5", "operateur": "Orange NE", "signal_rssi": 22}


def test_operateur_non_enregistre():
    script = {"AT": b"OK\r\n", "AT+CREG?": b"+CREG: 2,0\r\nOK\r\n", "AT+COPS?": b"+COPS: 0\r\nOK\r\n", "AT+CSQ": b"+CSQ: 99,99\r\nOK\r\n"}
    assert network_test.test("COM3", open_serial=lambda *a, **k: FakeSerial(script))["enregistre"] is False


def test_api_test_operateur(tmp_path, monkeypatch):
    monkeypatch.setenv("DNS_DB", str(tmp_path / "t3.db"))
    c = TestClient(app, base_url="http://127.0.0.1")
    h = {"Authorization": "Bearer " + c.post(
        "/api/inscription", json={"nom": "admin3", "mot_de_passe": "un-long-mot-de-passe"}).json()["jeton"]}
    monkeypatch.setattr("app.network_test.test", lambda *a, **k: {"enregistre": True, "operateur": "Moov NE"})
    assert c.post("/api/test-operateur", json={"port": "COM3"}, headers=h).json()["operateur"] == "Moov NE"

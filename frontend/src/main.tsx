import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Device = Record<string, unknown> & { adresse: string; pris_en_charge: boolean; avertissements?: string[] };

const LABELS: [string, string][] = [
  ["pilote", "Pilote"], ["fabricant", "Fabricant"], ["modele", "Modèle"], ["firmware", "Firmware"],
  ["materiel", "Matériel"], ["operateur", "Opérateur"], ["code_reseau", "Code réseau"],
  ["verrou_sim", "Verrou SIM"], ["essais_restants", "Essais restants"], ["analyse", "Analyse"],
];

let token = "";

async function api(url: string, body?: unknown) {
  const r = await fetch(url, {
    method: body ? "POST" : "GET",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Données invalides (mot de passe : 10 caractères minimum).");
  return data;
}

function Login({ done }: { done: () => void }) {
  const [configured, setConfigured] = useState(true);
  const [nom, setNom] = useState("");
  const [pw, setPw] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { api("/api/etat").then(d => setConfigured(d.configure)).catch(() => setError("Agent local injoignable.")); }, []);
  return (
    <main><section>
      <h2>{configured ? "Connexion" : "Créer le compte administrateur"}</h2>
      <input placeholder="Nom" value={nom} onChange={e => setNom(e.target.value)} />
      <input type="password" placeholder="Mot de passe (10 min.)" value={pw} onChange={e => setPw(e.target.value)} />
      <button onClick={async () => {
        try {
          token = (await api(configured ? "/api/connexion" : "/api/inscription", { nom, mot_de_passe: pw })).jeton;
          done();
        } catch (e) { setError((e as Error).message); }
      }}>Valider</button>
      {error && <p role="alert">{error}</p>}
    </section></main>
  );
}

function Unlock() {
  const [ports, setPorts] = useState<{ port: string; description: string }[]>([]);
  const [port, setPort] = useState("");
  const [code, setCode] = useState("");
  const [facility, setFacility] = useState("reseau");
  const [ok, setOk] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/ports").then(setPorts).catch(() => {}); }, []);
  return (
    <main>
      <section>
        <h2>Déverrouillage par code officiel</h2>
        <p>Valable uniquement avec le code (NCK) déjà fourni par l'opérateur, et seulement si
           l'appareil expose un port série/AT (la plupart des clés USB ; les MiFi uniquement
           Wi-Fi ne sont pas pris en charge ici). Aucun code n'est deviné ni généré.</p>
        <select value={port} onChange={e => setPort(e.target.value)}>
          <option value="">Choisir le port…</option>
          {ports.map(p => <option key={p.port} value={p.port}>{p.port} — {p.description}</option>)}
        </select>
        <select value={facility} onChange={e => setFacility(e.target.value)}>
          <option value="reseau">Verrou opérateur (NCK)</option>
          <option value="sous_reseau">Verrou sous-réseau (NSCK)</option>
          <option value="fournisseur">Verrou fournisseur (SPCK)</option>
          <option value="corporate">Verrou corporate (CCK)</option>
        </select>
        <input placeholder="Code fourni par l'opérateur" value={code} onChange={e => setCode(e.target.value)} />
        <label><input type="checkbox" checked={ok} onChange={e => setOk(e.target.checked)} />
          Je confirme que ce code provient de l'opérateur et que je suis autorisé à déverrouiller cet appareil.</label>
        <button onClick={async () => {
          setError(""); setResult(null);
          try { setResult(await api("/api/deverrouiller", { port, code, type_verrou: facility, confirmation: ok })); }
          catch (e) { setError((e as Error).message); }
        }}>Déverrouiller</button>
        {error && <p role="alert">{error}</p>}
        {result && <pre>{JSON.stringify(result, null, 2)}</pre>}
      </section>
      <section>
        <h2>Test de compatibilité opérateur</h2>
        <p>Insérez la carte SIM à tester, puis vérifiez l'enregistrement réseau. Aucune donnée de
           la carte (numéro, IMSI) n'est lue.</p>
        <button onClick={async () => {
          setError(""); setResult(null);
          try { setResult(await api("/api/test-operateur", { port })); }
          catch (e) { setError((e as Error).message); }
        }}>Tester l'opérateur sur le port sélectionné</button>
      </section>
    </main>
  );
}

function Admin() {
  const [history, setHistory] = useState<Device[]>([]);
  const [profiles, setProfiles] = useState<{ modele: string; fabricant: string; source: string }[]>([]);
  const [message, setMessage] = useState("");
  const load = () => Promise.all([api("/api/historique"), api("/api/profils")])
    .then(([h, p]) => { setHistory(h); setProfiles(p); }).catch(e => setMessage(e.message));
  useEffect(() => { load(); }, []);
  return (
    <main>
      <section>
        <h2>Fiches d'appareils ({profiles.length})</h2>
        <p>Importer un fichier JSON de fiches :</p>
        <input type="file" accept=".json" onChange={async e => {
          const file = e.target.files?.[0];
          if (!file) return;
          try {
            const r = await api("/api/profils", JSON.parse(await file.text()));
            setMessage(`${r.importes} fiche(s) importée(s).`); load();
          } catch (err) { setMessage((err as Error).message); }
        }} />
        {message && <p>{message}</p>}
        {profiles.map(p => <p key={p.modele}>{p.fabricant} {p.modele} — source : {p.source}</p>)}
      </section>
      <section>
        <h2>Historique ({history.length})</h2>
        {history.map((h, i) => (
          <p key={i}>{new Date(Number(h.date) * 1000).toLocaleString("fr-FR")} — {h.adresse} — {String(h.modele ?? (h.pris_en_charge ? "modèle non communiqué" : "non pris en charge"))}</p>
        ))}
      </section>
    </main>
  );
}

function App() {
  const [logged, setLogged] = useState(false);
  const [tab, setTab] = useState<"scan" | "deverrouillage" | "admin">("scan");
  const [ip, setIp] = useState("");
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function scan() {
    setBusy(true); setError(""); setDevices(null);
    try {
      const body = await api("/api/scan" + (ip ? `?ip=${encodeURIComponent(ip.trim())}` : ""));
      setDevices(body.appareils);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Agent local injoignable.");
    } finally { setBusy(false); }
  }

  const header = <header>DNS AFRIQUE <b>5G UNLOCK</b></header>;
  if (!logged) return <>{header}<Login done={() => setLogged(true)} /></>;

  return (
    <>
      {header}
      <nav>
        <button onClick={() => setTab("scan")}>Scanner</button>
        <button onClick={() => setTab("deverrouillage")}>Déverrouillage</button>
        <button onClick={() => setTab("admin")}>Administration</button>
      </nav>
      {tab === "admin" ? <Admin /> : tab === "deverrouillage" ? <Unlock /> : <main>
        <section>
          <input value={ip} onChange={e => setIp(e.target.value)} placeholder="Adresse du routeur (facultatif)" />
          <button onClick={scan} disabled={busy}>{busy ? "Analyse…" : "Scanner"}</button>
          <p>Lecture seule : aucun code n'est envoyé au routeur.</p>
        </section>
        {error && <section role="alert">{error}</section>}
        {devices?.length === 0 && <section>Aucune passerelle détectée.</section>}
        {devices?.map(d => (
          <section key={d.adresse}>
            <h2>{d.adresse} — {d.pris_en_charge ? "Pris en charge (lecture)" : "Non pris en charge"}</h2>
            {d.pris_en_charge && <dl>{LABELS.map(([k, l]) => (
              <div key={k}><dt>{l}</dt><dd>{String(d[k] ?? "non communiqué")}</dd></div>))}</dl>}
            {(d.apn as { nom: string; apn: string }[] | undefined)?.map((a, i) => <p key={i}>APN : {a.nom} — {a.apn}</p>)}
            {d.avertissements?.map(a => <p key={a}>{a}</p>)}
          </section>
        ))}
      </main>}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);

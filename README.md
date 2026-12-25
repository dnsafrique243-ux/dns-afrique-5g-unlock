# DNS AFRIQUE 5G UNLOCK — phase 4

## Démarrer (Python 3.11+, Node 20+)
    cd frontend && npm install && npm run build
    cd ../backend && pip install -r requirements.txt
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
Puis ouvrir http://127.0.0.1:8000 sur le PC connecté au routeur.

Créez le compte administrateur au premier lancement. Ne pas exposer l'agent sur le réseau (pas de HTTPS).

## État des fonctions
| Fonction | État |
|---|---|
| Détection de la passerelle (Windows, Linux) | Faite |
| Lecture Huawei HiLink, ZTE goform | Faite, testée sur réponses simulées seulement, jamais sur un vrai routeur |
| Autres marques | Non prises en charge |
| Compte administrateur, historique, fiches importables (SQLite local) | Fait |
| Analyse du verrou et conseil NCK officiel | Faite (conseil, aucun envoi de code) |
| Lecture des APN Huawei | Faite, testée sur réponses simulées |
| Saisie du code NCK officiel (AT+CLCK, norme 3GPP 27.007) | Faite, testée sur réponses simulées. Nécessite un port série/AT ; non valable pour un MiFi accessible uniquement en Wi-Fi |
| Test de compatibilité opérateur (AT+CREG, AT+COPS, AT+CSQ) | Fait, testé sur réponses simulées uniquement |
| Écriture APN | Non fait : exige un vrai routeur pour être validé |
| Supabase / PostgreSQL | Non fait : exige votre projet Supabase |
| Android (Capacitor), Windows (Tauri) | Non fait |
| Logo officiel | À fournir |

Certains routeurs exigent d'être connecté à leur interface avant de répondre.
N'utiliser que sur des appareils que vous possédez ou êtes autorisé à gérer.

## Format d'un fichier de fiches
    [{"modele": "B535-232", "fabricant": "Huawei", "source": "manuel officiel", "notes": ""}]

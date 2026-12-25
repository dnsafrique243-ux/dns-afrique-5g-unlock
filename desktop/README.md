# Application Windows — à compiler, pas encore testée

Ce dossier contient le vrai projet Tauri (pas une simulation), mais aucun
.exe/.msi n'a été compilé ni testé : cet environnement est Linux, sans machine
Windows pour vérifier le résultat.

## Option recommandée : compilation automatique par GitHub (réelle, pas simulée)
1. Mettez tout ce dossier `dns/` dans un dépôt GitHub.
2. Onglet **Actions** → « Construire l'application Windows » → *Run workflow*.
   GitHub compile réellement sur une machine Windows et dépose un fichier
   `.msi` téléchargeable dans les résultats du job (section *Artifacts*).
3. Installez ce `.msi` sur le PC Windows : double-clic, sans terminal.
   Python 3.11+ doit être installé une fois sur ce PC (python.org, case
   « Add to PATH » cochée).

## Option manuelle (sur un vrai PC Windows avec Rust + Node 20)
    cd frontend && npm install && npm run build
    cd ../desktop && npm install -g @tauri-apps/cli
    tauri build
Le `.msi` apparaît dans `src-tauri/target/release/bundle/msi/`.

## Manque encore
- Icône officielle DNS AFRIQUE 5G (`src-tauri/icons/icon.ico`) : à fournir, sinon
  l'icône par défaut de Tauri est utilisée.
- Un essai réel sur Windows pour confirmer que la fenêtre se lance et que
  l'agent démarre correctement.

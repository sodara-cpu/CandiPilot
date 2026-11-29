# CandiPilot v2

Plateforme qui automatise la candidature de bout en bout : recherche des offres, matching, adaptation du CV
et de la lettre, dépôt sur le site de l'employeur. L'utilisateur n'intervient que quand c'est indispensable
(connexion, vérification anti-robot, question sans réponse) : il reçoit alors une notification.

```
n8n ─ planning (découverte toutes les 6 h) ─ récapitulatif du soir ─ e-mails de notification
 │
API CandiPilot (FastAPI)  ── Claude : matching, CV adapté, lettre, pilotage des formulaires
 │   file de tâches en base ── worker séparé (découverte → analyse → préparation)
 │
Extension Chrome = les « mains » : ouvre l'offre, envoie la page à l'API, exécute les actions décidées
 └─ connexion / CAPTCHA / question → arrêt, notification, l'utilisateur intervient, « Reprendre »
```

## Principes

- **Claude décide, l'extension exécute, des règles déterministes autorisent.** La machine à états
  (`backend/candipilot/services/pipeline.py`) est la seule source de vérité.
- **Aucun mot de passe** n'est saisi ni stocké : l'extension utilise les sessions de l'utilisateur.
- **Aucun CAPTCHA contourné** : arrêt et notification.
- **Registre des sites** (`services/sites.py`) : `auto` (l'agent envoie), `prefill` (l'agent remplit,
  l'utilisateur clique), `forbidden`. Les niveaux par défaut sont prudents et modifiables par utilisateur ;
  ce ne sont pas des vérifications juridiques des conditions d'utilisation.
- **Aucune invention** : le CV adapté ne garde que les employeurs et écoles présents dans le CV d'origine
  (`documents.guard_cv`) ; une question obligatoire sans réponse est posée à l'utilisateur, puis mémorisée.
- **« Envoyée » seulement avec une preuve** (texte de confirmation lu + capture d'écran). Ambiguïté ou coupure
  après le clic d'envoi : « à vérifier », jamais de nouvel essai automatique (pas de doublon).
- **Mode écran (extension 3.0, par défaut)** : comme Claude in Chrome. À chaque tour, l'extension envoie une capture
  de l'onglet et la liste des éléments positionnés ; Claude répond avec l'outil « computer use » d'Anthropic (clic,
  frappe, touche, défilement, zoom) et deux outils CandiPilot (`upload_document`, `report`). L'extension exécute ces
  actions comme de vrais évènements via `chrome.debugger` (bandeau Chrome « a commencé le débogage », normal).
  Garde-fous côté extension : clic sur un bouton d'envoi refusé si le site n'est pas en envoi automatique, frappe
  refusée dans un champ mot de passe. 40 tours, 20 minutes, 3 tentatives. Si le modèle ne propose pas la vision
  écran, bascule automatique sur le mode texte (liste des éléments, capture si perdu).
- **Suivi Google Sheet** (Réglages › Suivi Google Sheet) : après chaque envoi confirmé, la ligne de l'offre passe à
  « Postulé le AAAA-MM-JJ », ou une ligne A à J est ajoutée, via un script Apps Script que le candidat publie.
- **Le texte des pages est une donnée, jamais une consigne** pour l'agent.
- **L'état affiché est l'état réel** : extension connectée (dernier passage < 5 min) ou « en attente »,
  état de chaque source à la dernière recherche, compteurs lus en base.

## Démarrer en local

```bash
cd backend
pip install -r requirements-dev.txt
cp ../.env.example .env          # ANTHROPIC_API_KEY vide = cerveau simulé
alembic upgrade head
uvicorn candipilot.main:app --reload    # http://127.0.0.1:8000/api/docs
python -m candipilot.worker             # dans un 2e terminal
```

Extension : télécharger `/extension.zip` depuis le site (bouton à l'étape 5 et dans Réglages > Extension), décompresser,
puis `chrome://extensions` → Mode développeur → « Charger l'extension non empaquetée » → dossier `candipilot-extension/`
(en local, le dossier `extension/` du dépôt). Recharger la page CandiPilot, puis « Relier l'extension ».

## n8n

Importer les workflows du dossier `n8n/` (menu Workflows → Import from file), définir dans n8n les variables
`CANDIPILOT_URL` et `CANDIPILOT_HOOKS_SECRET` (même valeur que côté CandiPilot), relier le nœud Gmail au compte
expéditeur, puis choisir un des deux modes de notification :

- **Relève** (n8n sur un Mac, non joignable depuis Internet) : `notifications-releve.json` + `CANDIPILOT_N8N_PULL=1`.
  n8n vient chercher les notifications toutes les 5 minutes ; rien à exposer.
- **Webhook** (n8n joignable en https) : `notifications-webhook.json` + `CANDIPILOT_N8N_WEBHOOK_URL`.

Avec `decouverte.json` actif, mettre `CANDIPILOT_INTERNAL_SCHEDULER=0`. Contrat des notifications : `services/notify.py`.

## Configuration (Render)

| Variable | Rôle | État sur candipilot-v2 |
|---|---|---|
| `DATABASE_URL` | PostgreSQL (Neon, base `candipilot_v2`) | configurée |
| `ANTHROPIC_API_KEY` | Claude (analyse, CV, lettre, agent) ; vide = cerveau simulé | configurée, crédit prépayé |
| `CANDIPILOT_PUBLIC_URL` | adresse du site (liens des notifications) | configurée |
| `FRANCE_TRAVAIL_CLIENT_ID/SECRET` | source France Travail | absente (source « non branchée ») |
| `ADZUNA_APP_ID/KEY` | source Adzuna | absente (source « non branchée ») |
| `CANDIPILOT_AGENT_MODE` | `screen` (défaut) ou `text` | défaut |
| `CANDIPILOT_MODEL_SCREEN` / `_FALLBACK` | modèles du mode écran | défaut (`claude-sonnet-5-5`, puis `claude-opus-5-5`) |
| `CANDIPILOT_BREVO_API_KEY` + `CANDIPILOT_MAIL_FROM` | e-mails directs (mot de passe oublié, alertes) via Brevo ; l'expéditeur doit être validé dans Brevo | absentes : « mot de passe oublié » indique que l'envoi n'est pas activé |
| `CANDIPILOT_N8N_PULL` + `CANDIPILOT_HOOKS_SECRET` | notifications par n8n | absentes : notifications dans l'application et l'extension seulement |

Déployer : pousser sur `v2`, puis Render → candipilot-v2 → Manual Deploy → Deploy latest commit (le dépôt est public :
pas de déploiement automatique). Les migrations s'appliquent au démarrage (`start.sh`). Le serveur gratuit s'endort
après 15 minutes sans requête : l'extension, qui contacte le serveur toutes les 2 minutes, le garde éveillé tant que
Chrome est ouvert ; pour un fonctionnement 24 h/24 sans ordinateur allumé, passer à une instance payante.

## Tests

```bash
cd backend
python -m pytest -q tests                       # parcours complet, SQLite (ou PostgreSQL via CANDIPILOT_TEST_DATABASE_URL)
python tests/e2e_extension.py                   # vraie extension dans Chrome, faux site carrières (aucune vraie candidature) :
                                                # 1. lien « Postuler » simple → formulaire → CV joint → confirmation + capture
                                                # 2. connexion : e-mail saisi, mot de passe par l'utilisateur, reprise sur place
                                                # 3. bouton invisible dans la page → capture d'écran → clic aux coordonnées
                                                # 4. formulaire ouvert dans un nouvel onglet → suivi par l'agent
                                                # 5. site « rempli, envoyé par moi » → tout rempli, envoi jamais cliqué
                                                # (mode écran, vrais clics et frappes via chrome.debugger)
```

## Structure

| Dossier | Rôle |
|---|---|
| `backend/candipilot/services/brain.py` | Claude (sorties structurées) et cerveau simulé |
| `backend/candipilot/services/agent.py` | Pilotage des formulaires et garde-fous |
| `backend/candipilot/services/pipeline.py` | Découverte, matching, préparation, transitions |
| `backend/candipilot/services/discovery/` | France Travail, Adzuna, API publiques des ATS, sites carrières (Société Générale, BPCE), Welcome to the Jungle |
| `backend/alembic/` | Migrations versionnées du schéma |
| `extension/` | Les « mains » (Chrome MV3), sans logique de décision |
| `n8n/` | Workflows : découverte planifiée, notifications, récapitulatif |
| `web/` | Interface (HTML, CSS, JavaScript sans dépendance) : voir [docs/DESIGN.md](docs/DESIGN.md) |
| `tools/ui/` | Démo locale, captures à 6 largeurs, parcours navigateur, Lighthouse |
| `docs/archive/` | Documentation de la v1 |

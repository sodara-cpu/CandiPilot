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
- **« Envoyée » seulement avec une preuve** (texte de confirmation lu + capture d'écran).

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

## Tests

```bash
cd backend
python -m pytest -q tests                       # parcours complet, SQLite (ou PostgreSQL via CANDIPILOT_TEST_DATABASE_URL)
python tests/e2e_extension.py                   # vraie extension dans Chrome : envoi + connexion (e-mail saisi, mot de passe par l'utilisateur)
```

## Structure

| Dossier | Rôle |
|---|---|
| `backend/candipilot/services/brain.py` | Claude (sorties structurées) et cerveau simulé |
| `backend/candipilot/services/agent.py` | Pilotage des formulaires et garde-fous |
| `backend/candipilot/services/pipeline.py` | Découverte, matching, préparation, transitions |
| `backend/candipilot/services/discovery/` | France Travail, Adzuna, API publiques des ATS |
| `backend/alembic/` | Migrations versionnées du schéma |
| `extension/` | Les « mains » (Chrome MV3), sans logique de décision |
| `n8n/` | Workflows : découverte planifiée, notifications, récapitulatif |
| `web/` | Interface (HTML, CSS, JavaScript sans dépendance) : voir [docs/DESIGN.md](docs/DESIGN.md) |
| `tools/ui/` | Démo locale, captures à 6 largeurs, parcours navigateur, Lighthouse |
| `docs/archive/` | Documentation de la v1 |

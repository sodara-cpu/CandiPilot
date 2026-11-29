# Parcours CandiPilot : état vérifié

Mis à jour le 29 novembre 2026, version `v2` déployée sur https://candipilot-v2.onrender.com, extension 2.2.1.

Légende : **vérifié réel** (production, vraies sources ou vrai compte), **vérifié simulé** (tests automatiques,
cerveau simulé ou faux site), **non vérifié**.

## 1. Le parcours

| Étape | Ce qui se passe | Vérification |
|---|---|---|
| Compte | Inscription e-mail + mot de passe, session par cookie | vérifié réel |
| Profil et CV | PDF texte importé ; prénom, nom, e-mail, téléphone, LinkedIn repris du CV dans les champs vides, à vérifier | vérifié simulé (parcours navigateur) |
| Recherche | Métiers, lieux, contrats et mots à éviter : obligatoires (filtrés sans IA) ; exigence et date : classement | vérifié réel |
| Mode d'envoi | « Je valide chaque envoi » ou « Envoi automatique » sur les sites autorisés, limite par jour | vérifié simulé |
| Ce qui est prêt | Étape finale du démarrage : profil, recherche, autorisations, sources, extension | vérifié simulé |
| Recherche d'offres | Sources ci-dessous, titre filtré par métier (termes FR/EN proposés par Claude), dédoublonnage par empreinte | vérifié réel |
| Analyse | Claude note chaque offre et explique (raisons, incompatibilités) ; critères obligatoires appliqués avant | vérifié réel |
| Préparation | CV adapté (sans élément absent du CV d'origine) et lettre | vérifié réel |
| Dépôt | Extension : fenêtre dédiée, Claude décide chaque étape, capture si perdu | vérifié simulé (Chrome réel, faux site) ; en production : formulaire Lever atteint et rempli |
| Confirmation | « Envoyée » seulement avec un texte de confirmation lu ; sinon « à vérifier » | vérifié simulé |
| Suivi | Accueil (état du pilote, compteurs, interventions), Candidatures, Offres | vérifié simulé et réel |

## 2. Sources d'offres

| Source | État | Détail |
|---|---|---|
| Société Générale (site carrières) | branchée | pages de recherche + fiches schema.org JobPosting |
| Groupe BPCE (Natixis, Banque Populaire, Caisse d'Epargne) | branchée | API JSON du site ; offre Natixis CIB trouvée et retenue en production |
| Welcome to the Jungle | branchée | sitemaps ; fiches lues par l'extension (le site refuse le serveur) |
| ~90 sites carrières (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) | branchés | API publiques ; surtout des entreprises tech |
| BNP Paribas | retirée | recherche interdite par son robots.txt ; ses offres arrivent par Welcome to the Jungle |
| France Travail, Adzuna | non branchées | clés absentes : affichées « Non branchée » |
| Crédit Agricole CIB | absente | site sans interface ouverte (requêtes WordPress protégées) |

Une source en panne apparaît à l'accueil et sur la page Offres avec sa raison ; les résultats des autres sources restent.

## 3. États d'une candidature

Retenue → Préparation → Prête à partir (ou À valider) → Envoi en cours → Envoyée (preuve) ;
Intervention (connexion, vérification, question) ; À envoyer par toi (site en mode « rempli ») ; À vérifier ;
Échec (motif) ; Écartée (offre expirée, site interdit, choix du candidat).

Reprise : après intervention, l'extension reprend dans le même onglet (connexion) ou la candidature repart en file.
Coupure (onglet fermé, Chrome quitté) : nouvel essai, 3 au plus ; après un clic d'envoi : « à vérifier », sans nouvel essai.

## 4. Tests

- `pytest` (23 tests) : mode écran (envoi avec preuve, confirmation inventée → « à vérifier », envoi bloqué sur site
  « rempli », connexion sans mot de passe, bascule texte si vision indisponible, crédit épuisé → remise en file), parcours complet, validation, limite quotidienne, site interdit, isolement des comptes,
  CAPTCHA et connexion, question mémorisée, crédit Claude épuisé, sources en panne, extension connectée,
  capture d'écran quand l'agent est perdu, interruptions sans doublon, sites carrières, Welcome to the Jungle.
- `tests/e2e_extension.py` : vraie extension 3.0 dans Chrome, faux site, 5 scénarios en mode écran (vrais clics,
  frappes et envoi de fichier via `chrome.debugger`), avec le cerveau simulé. Le mode écran avec le vrai Claude
  n'est vérifiable qu'en production (clé sur Render).
- `tools/ui/flow.py` : parcours navigateur (inscription, démarrage, validations, ajout d'annonce, réglages).

Aucune vraie candidature n'a été déposée pour tester le logiciel.

## 5. Constaté en production et corrigé

| Constat | Cause | Correction |
|---|---|---|
| Recherche sans résultat visible | Crédit Claude à 0 $ ; erreur non affichée | Message « Analyse en pause » ; tâches reportées sans s'épuiser |
| 10 000 offres hors sujet | Première recherche sans filtre par métier | Filtre par titre avant toute lecture ; « Pertinentes » par défaut |
| Préparation bloquée | Sonnet refuse l'outil imposé | Repli automatique sur l'outil proposé |
| « Je ne trouve pas Postuler » (Agicap, Natixis) | Liens non transmis à l'agent | Liens « Postuler » transmis ; capture si perdu |
| Faux CAPTCHA (Lever) | Widget invisible pris pour un défi | CAPTCHA bloquant seulement s'il est affiché |
| Boucle « Avez-vous postulé ? » (WTTJ, BPCE) | Formulaire ouvert dans un nouvel onglet | Onglet suivi par l'agent |
| Rien ne bouge la nuit | Serveur gratuit endormi, worker arrêté | L'extension le garde éveillé ; tâches reprises au réveil |

## 6. Limites connues

- Les dépôts exigent Chrome ouvert sur l'ordinateur avec l'extension reliée. Le téléphone sert au suivi.
- Portails demandant un code par e-mail (Oracle de BPCE probable) : l'utilisateur saisit le code ; non vérifié.
- Welcome to the Jungle impose un compte pour ses candidatures directes : connexion à faire une fois.
- Le registre des sites (auto / rempli / interdit) n'est pas une analyse juridique des conditions d'utilisation.
- Coût Claude : le mode écran envoie une capture par tour (3 gardées dans la conversation) : compter environ
  0,10 à 0,40 $ par candidature selon la longueur du formulaire.

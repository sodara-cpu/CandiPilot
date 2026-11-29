# Ergonomie et design : changements de novembre 2026

Branche `ergonomie`, issue de `v2`. Frontend uniquement (`web/assets/app.js`, `web/assets/app.css`, `web/index.html`)
et un outil de test (`tools/ui/flow.py`). Serveur, extension, API, données, modes et limites d'envoi : inchangés.

## Diagnostic (constaté avec les données de démonstration de `tools/ui/serve.py`)

| Constat | Effet pour l'utilisateur |
|---|---|
| Six compteurs « Ce qui a été fait », souvent à 0, en plus du quota dans le bandeau | On ne voit pas où l'on en est |
| « Ta recherche » et « Ce que tu autorises » recopiaient les Réglages en deux cartes | Colonne de droite longue, peu utile |
| Boutons principaux de la même couleur que le texte et les bandeaux (bleu nuit) | L'action principale ne ressort pas |
| Vocabulaire variable : Pertinentes, Prête à partir, Envoyée, dossiers prêts ou en préparation | États difficiles à distinguer |
| « Confirme ce que CandiPilot peut faire » réaffiché à un utilisateur configuré sur un nouveau navigateur | Bruit, doute |
| `tools/ui/flow.py` cherchait « Valider l'envoi », renommé la veille | Parcours de test en échec |

## Ce qui a changé

1. **Couleur d'action cobalt** (`--action`, contraste 7,9:1 sur blanc) pour les boutons principaux et les liens
   d'action ; le bleu nuit reste la structure. Confirmée = vert (étiquettes, tampon de preuve), à toi = ambre,
   écartée = gris. Contour de focus visible partout.
2. **Parcours en tête de l'accueil** : Profil, Critères, Offres retenues, Dossiers prêts, En cours, Confirmées.
   Étapes faites en vert, étape en cours en cobalt, chiffres réels, chaque étape mène à la liste filtrée.
   Remplace les six compteurs. Sur mobile, défilement horizontal centré sur l'étape en cours.
3. **Accueil selon la situation** : pilote en pause (bouton « Reprendre le pilote »), service indisponible,
   extension non connectée (bouton « Relier l'extension »), signal attendu (« Lancer les N candidatures »),
   intervention, rien à faire. Une seule action principale par situation.
4. **Réglages actifs** : une carte au lieu de deux (métiers, lieux, contrats, exigence, mode d'envoi et limite).
5. **Vocabulaire unique**, aligné sur les états métier :

   | État | Libellé |
   |---|---|
   | `matched` | Offre retenue |
   | `preparing` | Dossier en préparation |
   | `queued` | Dossier prêt |
   | `awaiting_validation` | Attend ton signal |
   | `applying` | Candidature en cours |
   | `prefilled` | À envoyer par toi |
   | `uncertain` | Envoi à vérifier |
   | `submitted` | Confirmée |
   | `failed` / `skipped` | Échec / Écartée |

   Filtres : Offres « Retenues / En analyse / Écartées / Toutes », Candidatures « Toutes / À toi / En cours /
   Confirmées / Écartées ».
6. **Prérequis visibles au bon moment** : le lancement au signal prévient si l'extension n'est pas connectée.
7. **Mobile** : bandeau de la prochaine action plus compact, quota et interrupteur sur une ligne.
8. Le rappel « Confirme ce que CandiPilot peut faire » n'est plus affiché quand des candidatures sont déjà parties.
9. **Cloche** : elle ouvre le panneau des notifications (action requise, à envoyer par toi, confirmée), avec les
   interventions en attente en tête et un lien vers chaque candidature. Le chiffre compte les notifications non lues ;
   ouvrir le panneau les marque comme lues (repère `notify_read` dans le journal, aucune colonne ajoutée). S'il ne
   reste que des interventions en attente, un simple point remplace le chiffre. API : `GET /api/notifications`,
   `POST /api/notifications/read`.
10. **Compte** : mot de passe oublié (lien valable 1 heure, à usage unique, réponse identique que le compte existe
    ou non, jeton retiré de l'adresse), changement de mot de passe (les autres navigateurs sont déconnectés) et
    d'adresse de connexion (mot de passe exigé), appareils connectés (déconnecter un navigateur, tous les autres, ou
    l'extension), téléchargement de toutes ses données (JSON), page Documents, retrait d'une offre (ne revient plus
    aux recherches), retrait d'une règle de site. Sessions web expirées après 30 jours sans activité. Aucune colonne
    ajoutée : les liens de réinitialisation sont des sessions de type `reset`.
11. **Légal et vérification** : mentions légales, politique de confidentialité et conditions d'utilisation
    (`web/assets/legal.js`, français et anglais, éditeur Christian SODARA), liées depuis le pied de la page d'accueil,
    les écrans de connexion et Réglages. Case de consentement obligatoire à l'inscription (événement `consent`, version
    des textes). Confirmation de l'adresse e-mail (lien 48 h, bandeau non bloquant, renvoi) dès qu'un canal d'e-mail
    est configuré ; migration `b7e5d1f0a9c3` (colonnes `users.email_verified_at` et `users.lang`, comptes existants
    considérés comme confirmés).
12. **Version anglaise** : sélecteur Français / English (en-tête du site, écrans de connexion, pages légales, menu du
    compte). L'interface reste écrite en français ; en anglais, chaque texte affiché est traduit à la volée par
    `web/assets/i18n-en.js` (clés = textes français, `{}` = partie variable). Les données de l'utilisateur et les
    textes déjà rédigés (lettres, preuves, questions des sites) sont marqués `translate="no"`. Langue gardée dans le
    navigateur et sur le compte (`users.lang`) : e-mails, notifications et analyses des offres suivent cette langue.
    Pour un nouveau texte : `python3 tools/i18n/extract.py` liste les clés, `python3 tools/i18n/coverage.py`
    (serveur de démonstration lancé) parcourt l'application en anglais et liste ce qui reste en français.

## Refonte des pages de l'outil (branche `refonte-interieur`)

Interface seulement : aucune route du serveur, aucun format de données ni comportement du moteur ne change.

- **Candidatures** : bandeau « N candidatures prêtes attendent ton signal » avec « Lancer les N » (même confirmation que
  l'accueil, `launchAll`) ; regroupement par ce qu'elles attendent (À toi, En cours, Confirmées, Écartées) ; ligne avec
  pastille d'entreprise (initiales), poste, lieu et date, pertinence, état, et l'action utile sur la ligne (Lancer,
  Traiter, J'ai envoyé, Vérifier, Réessayer) ; toute la ligne ouvre la fiche.
- **Offres** : liste pleine largeur (le panneau des sources devient une bande d'une ligne qui se déplie) ; une ligne par
  offre (pastille, entreprise, poste, lieu, source, date, pertinence) ; l'état n'est affiché que s'il apprend quelque
  chose ; l'ascenseur n'occupe de place que s'il y a plusieurs pages ; « Tout sélectionner » sur la ligne du compteur.
- **Réglages** : navigation à icônes (même langage que la barre latérale), en-tête de section avec une phrase
  d'explication, suggestions de métiers repliées quand des métiers sont déjà choisis.
- **Fiche candidature** : pastille d'entreprise dans l'en-tête, un seul « Écarter l'offre » quand une action est attendue.
- Corrections : traductions manquantes vues en production (état du pilote, sources, repères de l'ascenseur), pastille
  d'état du pilote qui débordait de la barre latérale.

Revenir en arrière : `git revert` du commit de la refonte (fichiers `web/assets/app.js`, `app.css`, `i18n-en.js`).

## Hors chantier (modèle de données), à décider séparément

- **Consentement gardé dans le navigateur** (`localStorage`) : un utilisateur configuré le revoit sur un autre
  navigateur ou téléphone. Correction propre : enregistrer côté serveur la date de confirmation des autorisations
  (colonne `users.consent_at` + migration). Non fait ici.

## Vérifications

- `pytest` : 30 tests passent. `tests/e2e_extension.py` : 6 scénarios dans Chrome passent (extension inchangée).
- `tools/ui/flow.py` : inscription et démarrage, ajout d'annonce et lancement, recherche et fiche, modale,
  réglages, menu du compte : tout passe, aucune erreur console.
- `tools/ui/shoot.py` à 390 et 1440 px : aucune erreur console, aucun débordement horizontal.
- Lighthouse (accueil, offres) : accessibilité 100, bonnes pratiques 100, performance 95.
- Clavier : chaque élément du parcours, du bandeau et des cartes reçoit un contour de focus visible.
- Aucune vraie candidature déposée.

## Revenir à la version précédente

- Avant fusion : ne rien faire, `v2` est intacte.
- Après fusion : `git revert <commits de la branche ergonomie>` sur `v2`, puis Render › Manual Deploy.
- Pour retirer seulement le nouveau style : supprimer le bloc « COUCHE REPÈRES » à la fin de `web/assets/app.css`.

# CandiPilot : décisions de conception et design system

Ce document sert à maintenir l'interface (`web/`). Il explique pourquoi elle est ainsi, comment la modifier sans la
dégrader, et comment vérifier le résultat.

## 1. Audit de départ (v2, avant refonte)

| Constat | Effet sur l'utilisateur | Traitement |
|---|---|---|
| Aucune page publique : `/` menait directement à la connexion | Un visiteur ne comprenait ni le produit, ni le fonctionnement, ni les garanties | Page d'accueil complète, rendue en HTML statique |
| Mode d'envoi automatique activé par défaut, sans explication | Automatisation opaque, consentement implicite | Étape « Ce que tu autorises », sans choix présélectionné |
| Note sur 100 affichée partout (« 85/100 ») | Précision invérifiable | Niveau lisible (très pertinente, pertinente, possible) toujours accompagné de ses raisons |
| Tableau de bord limité aux interventions et à quatre chiffres | Pas de vue sur ce qui se passe ni sur la suite | Centre de pilotage : pilote, à toi de jouer, en ce moment, derniers envois, résumé des critères et autorisations |
| Liste des candidatures sans recherche ni tri | Introuvable au-delà de quelques dizaines | Recherche, tri, filtres par état, compteur annoncé aux lecteurs d'écran |
| Écran blanc pendant le chargement, boutons sans retour | Doute sur la prise en compte des actions | Squelettes, boutons occupés, notifications |
| Suppression confirmée par `confirm()` du navigateur | Rupture visuelle, texte non maîtrisé | Modale native `<dialog>` |
| Texte tertiaire #7B8C88 (3,5:1) | Contraste insuffisant (WCAG AA) | #62726D (5,1:1) |
| Erreur 401 dans la console à chaque visite anonyme | Bruit, pénalité Lighthouse | `GET /api/auth/session` (voir §8) |
| Navigation mobile sans icônes, libellés tronqués au démarrage | Repérage plus lent au pouce | Barre d'onglets avec icônes, progression « Étape n sur 5 » |

## 2. Benchmark

Les interfaces citées dans le brief (Google, Material Design 3, Linear, Stripe, Notion, Airbnb, LinkedIn, Indeed,
Welcome to the Jungle, Teal, Simplify) n'ont pas été inspectées en direct pour cette refonte. Les principes ci-dessous
viennent de la connaissance publique de ces produits et de Material Design 3, pas d'une analyse de leurs écrans actuels.

| Principe retenu | Inspiré de | Application dans CandiPilot |
|---|---|---|
| Couches d'état plutôt qu'effets décoratifs | Material Design 3 | `--hover` et `--press` sur tous les éléments interactifs |
| Rôles typographiques nommés | Material Design 3 | `--t-display` à `--t-caption` |
| Zones tactiles de 44 px au moins | Material, directives d'Apple | `--touch` |
| Une action principale par écran | Stripe, Linear | Un seul bouton plein par zone |
| Montrer le produit plutôt que l'illustrer | Stripe, Linear | Aperçus construits avec les vrais composants, signalés « données d'exemple » |
| Transparence sur ce qui est fait en ton nom | Airbnb (confiance), Teal et Simplify (suivi) | Fiche candidature : raisons, documents, historique, preuve |
| Divulgation progressive | Notion | Règles par site et ajout d'annonce repliés par défaut |

## 3. Direction artistique : « le dossier bien tenu »

CandiPilot est un assistant de carrière, pas un robot. L'identité reprend l'univers concret de la candidature : le
papier, l'encre, le tampon qui atteste l'envoi.

- **Papier lumineux et encre verte** (`--bg`, `--ink`, `--primary`) : sérieux et calme, sans les violets et les
  dégradés des produits génériques.
- **Le tampon bleu** (`.stamp`) est l'élément signature. Il n'apparaît que sur une candidature dont le site a confirmé
  la réception. Une seule animation l'accompagne, quand la fiche s'ouvre.
- **L'ocre signale « à toi de jouer »** : c'est la seule couleur d'alerte courante. Le rouge est réservé aux erreurs
  et aux actions irréversibles.
- **Des surfaces plutôt que des cartes** : bordures fines, aucune ombre sur les éléments posés, ombres réservées à ce
  qui flotte (menu, modale, notification).
- **Le ton** : tutoiement, phrases courtes, verbes d'action. Aucune promesse de résultat, aucun chiffre inventé.

## 4. Jetons (`web/assets/app.css`, bloc `:root`)

Toute valeur visuelle passe par un jeton : un composant ne contient jamais de couleur ni de taille en dur.

### Couleurs

| Jeton | Valeur | Rôle | Contraste |
|---|---|---|---|
| `--bg` | #F7F9F8 | fond de page | |
| `--surface` / `--surface-2` | #FFFFFF / #F0F3F1 | surfaces, remplissages discrets | |
| `--ink` | #14302A | texte principal | 14,1:1 sur blanc |
| `--ink-2` | #4A5C57 | texte secondaire | 7,1:1 |
| `--ink-3` | #62726D | légendes, indications | 5,1:1 |
| `--line` / `--line-2` | #DCE3E0 / #C5D0CB | séparateurs, bordures de champs | |
| `--primary` | #1B4D3E | action principale | 9,6:1 avec texte blanc |
| `--stamp` / `--stamp-bg` | #2B4C9B / #E9EEF8 | envoyé, preuve, focus | 6,9:1 |
| `--you` / `--you-bg` | #8F520F / #FBF1E3 | intervention attendue | 5,6:1 |
| `--ok` / `--ok-bg` | #2E6B4F / #E6F1EB | actif, réussi | 5,5:1 |
| `--bad` / `--bad-bg` | #A23A30 / #F9E9E6 | erreur, suppression | 6,6:1 sur blanc |

### Typographie

Police **Public Sans** (licence SIL Open Font, hébergée dans `web/assets/`, 27 Ko, aucun appel à un service tiers).
Elle est lisible en petite taille, sobre, et ses chiffres tabulaires alignent les compteurs.

| Rôle | Jeton | Taille / interligne |
|---|---|---|
| Titre d'accueil | `--t-display` | 36 à 56 px / 1,04 |
| Titre de page | `--t-headline` | 24 à 30 px / 1,2 |
| Titre de section | `--t-title-l` | 21 px / 1,3 |
| Titre de bloc | `--t-title` | 16 px / 1,4 |
| Texte d'introduction | `--t-body-l` | 17 px / 1,6 |
| Texte courant | `--t-body` | 15 px / 1,6 |
| Libellé | `--t-label` | 13 px gras |
| Légende | `--t-caption` | 13 px / 1,45 |

### Espacements, rayons, ombres, mouvements

- Espacements sur une grille de 4 px : `--s1` (4) à `--s9` (96).
- Rayons : `--r1` 6 px (étiquettes), `--r2` 8 px (boutons, champs, puces), `--r3` 12 px (surfaces). Aucune pilule.
- Ombre unique `--shadow-float`, pour les éléments flottants seulement.
- Mouvement : `--dur` 160 ms, courbe `--ease`. Tout est neutralisé si l'utilisateur demande moins d'animations.

### Points de rupture

| Largeur | Disposition |
|---|---|
| Plus de 1100 px | Tableau de bord en deux colonnes (contenu et résumé) |
| 900 à 1100 px | Une colonne, résumé en grille de deux |
| Moins de 900 px | Barre d'onglets en bas, barre supérieure avec le menu du compte, page de connexion sans panneau latéral |
| Moins de 600 px | Formulaires sur une colonne, boutons pleine largeur, tableaux transformés en listes |

## 5. Composants

| Composant | Classes / élément | Notes |
|---|---|---|
| Bouton | `.btn`, `.secondary`, `.text`, `.danger`, `.lg` | `aria-busy="true"` affiche un indicateur et bloque le double clic (fonction `busy`) |
| Bouton icône | `.icon-btn` | toujours un `aria-label` |
| Champ | `.field` + `label.label` + `.hint` + `.err` | erreurs signalées par `aria-invalid` et un message en clair |
| Étiquettes saisies | `.tags` | Entrée ou virgule pour ajouter, retour arrière pour retirer |
| Puces | `.chip` (case) et `button.chip-btn` (filtre, `aria-pressed`) | |
| Option détaillée | `.option` | choix exclusif expliqué (mode d'envoi, exigence) |
| Interrupteur | `.switch` + `role="switch"` | pilote actif ou en pause |
| État | `.status.run`, `.you`, `.sent`, `.off` | quatre familles seulement |
| Pertinence | `.fit[data-level]` | un mot et trois barres, jamais un pourcentage |
| Tampon | `.stamp`, `.press` | réservé aux envois confirmés |
| Liste | `.list` + `.item` | se réorganise sur mobile |
| Tableau | `.table` | devient une liste sous 600 px |
| Surface | `.panel`, `.panel-pad`, `.panel-head` | |
| Intervention | `.todo`, `.todo.calm` | barre ocre si l'utilisateur est attendu |
| Annonce | `.notice`, `.notice.info` | |
| Modale | `<dialog>` + `confirmDialog()` | focus piégé et Échap fournis par le navigateur |
| Notification | `.toast` dans `#toasts` (`role="status"`) | erreurs affichées six secondes |
| Info-bulle | `tip(texte, "start" ou "end")` | au survol et au focus clavier, liée par `aria-describedby` |
| Menu | `.menu` + `[aria-haspopup=menu]` | fermeture par Échap ou clic extérieur |
| Chargement | `.sk` | squelettes à la place des écrans blancs |
| État vide | `.empty` | dit quoi faire ensuite, jamais seulement « rien » |

Icônes : un seul jeu au trait (1,75 px), défini une fois dans `web/index.html` (`<symbol id="i-…">`) et appelé par
`icon("nom")`. Une icône accompagne toujours un texte, sauf sur les boutons icônes, qui ont alors un `aria-label`.

## 6. Écrans et parcours

| Adresse | Écran | Rôle |
|---|---|---|
| `/` | Accueil public | Comprendre le produit, ses garanties, commencer |
| `#/inscription`, `#/connexion` | Authentification | Validation en direct, affichage du mot de passe |
| `#/demarrer` | Démarrage en 5 étapes | CV, coordonnées, recherche, autorisations, extension. Reprend à la première étape incomplète |
| `#/accueil` | Centre de pilotage | Ancienne adresse `#/a-faire` redirigée |
| `#/candidatures[/id]` | Suivi et fiche | Raisons, preuve, lettre, documents, historique |
| `#/offres` | Offres analysées | Décision prise pour chaque offre, ajout d'une annonce |
| `#/reglages/<section>` | Réglages | profil, recherche, autorisations, réponses, extension, données |

## 7. Règles de contenu

- Tutoiement, phrases en minuscules, aucune majuscule de titre, aucun tiret long.
- Un bouton dit ce qu'il fait, et la notification reprend le même verbe (« Écarter l'offre » donne « Offre écartée »).
- Aucune donnée fictive présentée comme réelle : les aperçus de la page d'accueil portent la mention « données d'exemple ».
- Aucune garantie qui ne correspond pas au code. Par exemple, on écrit « ton mot de passe n'est jamais saisi ni
  enregistré par CandiPilot » (vrai dans `services/agent.py` et `extension/content.js`), mais rien sur un chiffrement
  des données au repos, qui n'est pas en place.

## 8. Changements techniques liés à la refonte

- **Ajout** de `GET /api/auth/session` (`{"authenticated": bool}`) pour que la page d'accueil sache si une session
  existe sans provoquer d'erreur 401. Aucun contrat existant n'a été modifié.
- L'accord donné à l'étape « Ce que tu autorises » est mémorisé dans le navigateur (`localStorage`). Le mode et la
  limite sont, eux, enregistrés côté serveur. Sur un autre appareil, une annonce invite à reconfirmer.
- La page d'accueil est en HTML statique dans `web/index.html` : elle s'affiche sans attendre le JavaScript.

## 9. Mesures (Lighthouse 12, profil mobile simulé, serveur local)

| Page | Avant (perf., access., bonnes prat.) | Après | LCP après | CLS | TBT |
|---|---|---|---|---|---|
| Accueil public | inexistante | 99 / 100 / 100 | 1,9 s | 0 | 0 ms |
| Connexion | 100 / 100 / 96 | 100 / 100 / 100 | 1,8 s | 0 | 0 ms |
| Tableau de bord | 100 / 95 / 96 | 99 / 100 / 100 | 2,1 s | 0 | 0 ms |
| Candidatures | 100 / 95 / 96 | 99 / 100 / 100 | 2,1 s | 0 | 0 ms |

L'INP ne se mesure qu'avec de vrais utilisateurs. Le TBT, son indicateur de laboratoire, est à 0 ms. Ces chiffres
sont pris sur un serveur local : en production (Render gratuit, mise en veille), le premier chargement sera plus lent.

## 10. Vérifier une modification

```bash
cd backend && python -m pytest -q tests     # moteur et API
python3 tools/ui/serve.py &                  # démo locale
python3 tools/ui/shoot.py /tmp/captures      # 6 largeurs, console, débordements
python3 tools/ui/flow.py                     # parcours réels dans le navigateur
```

## 11. Limites connues

- Le suivi des **réponses des employeurs** n'existe pas : aucune donnée n'est disponible dans le système.
- **Tarifs, mentions légales et politique de confidentialité** sont absents : ils dépendent de décisions qui ne
  sont pas prises (offre commerciale, structure juridique).
- L'extension n'est pas publiée sur le Chrome Web Store : son installation reste manuelle.
- Les aperçus de la page d'accueil sont faits avec les vrais composants, mais ils ne sont pas des captures réelles.

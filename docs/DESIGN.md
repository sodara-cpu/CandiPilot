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

## 3. Direction artistique : « bureau privé »

CandiPilot est un assistant de carrière, pas un robot. Son identité s'inspire d'un bureau privé : papier blanc,
encre bleu nuit, titres composés en romain, et le tampon qui atteste chaque envoi. Elle se distingue volontairement de
WeSkool (vert profond, fond crème, grotesque en graisse 800, grandes cartes arrondies), avec laquelle la première
version de CandiPilot partageait presque la même couleur d'action.

- **Papier blanc froid et encre bleu nuit** (`--bg`, `--ink`, `--primary`) : la sobriété des services financiers
  haut de gamme, sans violet, sans dégradé, sans crème.
- **Titres en Newsreader** (romain) et texte en Public Sans : le contraste entre un titre éditorial et une interface
  nette porte l'impression de qualité. Le romain sert aux titres de page et aux chiffres clés, jamais au texte courant.
- **Le tampon bleu** (`.stamp`) est l'élément signature. Il n'apparaît que sur une candidature dont le site a confirmé
  la réception. Une seule animation l'accompagne, quand la fiche s'ouvre.
- **L'ocre signale « à toi de jouer »** : c'est la seule couleur d'alerte courante. Le rouge est réservé aux erreurs
  et aux actions irréversibles.
- **Formes tenues** : rayons de 6 et 10 px, bordures fines, navigation marquée par un trait d'encre plutôt que par
  une pastille remplie, ombres réservées à ce qui flotte (menu, modale, notification).
- **Un seul bandeau nuit** sur la page d'accueil, pour la section des garanties : c'est le moment de confiance.
- **Le ton** : tutoiement, phrases courtes, verbes d'action. Aucune promesse de résultat, aucun chiffre inventé.

### Couche « Atelier » (profondeur et matière)

Ajoutée en fin de `app.css`, après étude de la finition de WeSkool (captures v8.1 et v9, `glass.css`), sans en reprendre la couleur ni la mise en page.

- Fond nacré légèrement teinté (`.backdrop`, trois halos radiaux bleu ardoise et pierre) au lieu d'un gris plat.
- Surfaces en verre (`--glass`, flou 20 px) et deux niveaux d'élévation (`--e1`, `--e2`) ; rayons hiérarchisés 10 / 18 / 24 px.
- Navigation en colonne flottante, icônes posées sur des tuiles, carte d'état du pilote en bas de colonne.
- Barre supérieure en verre : fil d'Ariane, recherche, cloche avec compteur, pastille utilisateur à initiales.
- Une seule surface sombre par écran : la carte « prochaine action » (bleu nuit, texture guillochée, accroche laiton, quota du jour, interrupteur du pilote).
- Tuiles d'icônes colorées par nature (intervention, information, envoi, succès) dans les listes et les alertes.
- Une seule chorégraphie d'entrée (apparition décalée), désactivée si l'utilisateur réduit les animations.
- Mesures après la couche : accueil performance 98, accessibilité 100 ; tableau de bord performance 97, accessibilité 100.

### Couche « Photographie »

Ajoutée en fin de `app.css`. Des natures mortes et des vues d'architecture dans la palette de la maison (papier blanc
froid, encre bleu nuit, laiton), sans personne ni texte, pour donner de la matière sans détourner du produit.
Images générées avec ElevenLabs (modèle Seedream 5.5), converties en WebP et rangées dans `web/assets/img/`.

| Fichier | Sujet | Emplacement |
|---|---|---|
| `accueil-bureau(-600).webp` | Papier, enveloppe scellée, stylo et tampon en laiton | Page d'accueil, sous l'aperçu de l'interface |
| `etape-1.webp` à `etape-4.webp` | Carnet, fiches triées, dossier préparé, enveloppe scellée | Les quatre étapes du fonctionnement |
| `securite-cle(-960).webp` | Clé en laiton sur enveloppe, cuir bleu nuit | Bandeau nuit « Ce que tu autorises » |
| `fin-toits(-960).webp` | Toits de Paris au petit matin | Dernier bandeau de la page d'accueil |
| `connexion-cabinet.webp` | Cabinet haussmannien à l'aube | Colonne gauche de la connexion et de l'inscription |
| `tableau-facade(-720).webp` | Façade de pierre en lumière rasante | En-tête « Bonjour » du tableau de bord |
| `candidatures-dossiers.webp` | Dossiers en lin bleu nuit, onglets laiton, étagère blanche | En-tête de la page Candidatures |
| `offres-fichier.webp` | Tiroir de fiches en chêne, loupe en laiton | En-tête de la page Offres |
| `reglages-instruments.webp` | Compas, règle et cadran en laiton sur sous-main bleu nuit | En-tête des Réglages |

Règles : toutes les images sont décoratives (`alt=""`), leurs dimensions sont déclarées, celles sous la ligne de
flottaison sont chargées à la demande (`loading="lazy"`), et un voile ou un masque garantit le contraste du texte posé
dessus. Pour en ajouter une, garder le même registre (lumière naturelle, palette restreinte, aucun texte) et viser
moins de 120 Ko.

## 4. Jetons (`web/assets/app.css`, bloc `:root`)

Toute valeur visuelle passe par un jeton : un composant ne contient jamais de couleur ni de taille en dur.

### Couleurs

| Jeton | Valeur | Rôle | Contraste |
|---|---|---|---|
| `--bg` | #F6F7F9 | fond de page | |
| `--surface` / `--surface-2` | #FFFFFF / #EEF1F5 | surfaces, remplissages discrets | |
| `--ink` | #101C2E | texte principal | 17,1:1 sur blanc |
| `--ink-2` | #475467 | texte secondaire | 7,7:1 |
| `--ink-3` | #5E6B7D | légendes, indications | 5,4:1 (4,8:1 sur `--surface-2`) |
| `--line` / `--line-2` | #E1E5EB / #C9D0DA | séparateurs, bordures de champs | |
| `--primary` | #172A46 | action principale, bandeau nuit | 14,4:1 avec texte blanc |
| `--night-ink` / `--brass` | #C9D3E3 / #E0B567 | texte et coches sur le bandeau nuit | 9,6:1 / 7,5:1 |
| `--stamp` / `--stamp-bg` | #2B4C9B / #E9EEF8 | envoyé, preuve, focus | 6,9:1 |
| `--you` / `--you-bg` | #8F520F / #FBF1E3 | intervention attendue | 5,6:1 |
| `--ok` / `--ok-bg` | #2E6B4F / #E6F1EB | actif, réussi | 5,5:1 |
| `--bad` / `--bad-bg` | #A23A30 / #F9E9E6 | erreur, suppression | 6,6:1 sur blanc |

### Typographie

Deux familles sous licence SIL Open Font, hébergées dans `web/assets/` (aucun appel à un service tiers) :

- **Newsreader** (58 Ko), romain dessiné pour l'écran : titres de page, titres de la page d'accueil, chiffres clés.
  Elle n'est pas préchargée, pour ne pas retarder l'affichage du texte.
- **Public Sans** (27 Ko) : tout le reste. Lisible en petite taille, chiffres tabulaires pour les compteurs.

| Rôle | Jeton | Taille / interligne |
|---|---|---|
| Titre d'accueil | `--t-display` | Newsreader 40 à 60 px / 1,02 |
| Titre de page | `--t-headline` | Newsreader 28 à 36 px / 1,12 |
| Titre de section | `--t-title-l` | 21 px / 1,3 |
| Titre de bloc | `--t-title` | 16 px / 1,4 |
| Texte d'introduction | `--t-body-l` | 17 px / 1,6 |
| Texte courant | `--t-body` | 15 px / 1,6 |
| Libellé | `--t-label` | 13 px gras |
| Légende | `--t-caption` | 13 px / 1,45 |

### Espacements, rayons, ombres, mouvements

- Espacements sur une grille de 4 px : `--s1` (4) à `--s9` (96).
- Rayons : `--r1` 6 px (étiquettes), `--r2` 6 px (boutons, champs, puces), `--r3` 10 px (surfaces). Aucune pilule.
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
| Accueil public | inexistante | 99 / 100 / 100 | 2,1 s | 0,001 | 0 ms |
| Connexion | 100 / 100 / 96 | 100 / 100 / 100 | 1,8 s | 0 | 0 ms |
| Tableau de bord | 100 / 95 / 96 | 98 / 100 / 100 | 2,3 s | 0 | 10 ms |
| Candidatures | 100 / 95 / 96 | 99 / 100 / 100 | 2,1 s | 0 | 0 ms |

Mesures « après » prises avec l'identité « bureau privé » (police Newsreader comprise) pour l'accueil et le tableau de
bord, et avec la version précédente pour la connexion et les candidatures.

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

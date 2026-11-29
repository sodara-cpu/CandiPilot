# Outils de contrôle de l'interface

Données de démonstration fictives, aucune donnée réelle.

```bash
python3 tools/ui/serve.py &                 # API + worker sur :8777, base de démo, attend « READY »
python3 tools/ui/shoot.py /tmp/captures     # captures de toutes les pages à 360, 390, 768, 1024, 1440, 1920 px
                                            # + erreurs console et débordements horizontaux
python3 tools/ui/flow.py                    # parcours réels : inscription, démarrage, validation, modale, réglages
tools/ui/lh.sh apres accueil "/"            # Lighthouse (performance, accessibilité, bonnes pratiques)
```

Prérequis : Playwright pour Python et Google Chrome (`CHROME`), Node pour Lighthouse.

<img src="logo/icone.svg" alt="" width="96">

# Véy out kouran

« Surveille ton courant », en créole réunionnais. Un petit logiciel Windows qui estime ce que ton PC coûte en électricité, **en euros**, qu'il soit utilisé, inactif, verrouillé, écran éteint ou en veille.

![Tableau de bord, données d'exemple](docs/capture.png)

## Ce qu'il fait

- Coût par jour, semaine, mois et année, avec le moment le plus cher
- Répartition selon l'état du PC et selon le composant
- Tarifs par fournisseur, pour la France et La Réunion, relevés chaque semaine avec leur source
- Suivi en arrière-plan, sans droits d'administrateur ni pilote
- Données gardées sur le PC. Le logiciel ne va en ligne que pour lire les tarifs

## Lancer

Il faut Windows 11 et Python 3 ; aucune bibliothèque à installer. Testé avec Python 3.15.

```
pythonw VeyOutKouran.pyw
```

Le tableau de bord s'ouvre dans une fenêtre. L'icône près de l'horloge permet de le rouvrir ou de quitter.

## Précision

C'est une **estimation**. La carte graphique est mesurée si elle est NVIDIA. Le processeur est estimé d'après sa charge, le reste d'après des valeurs fixes, réglables dans Réglages. Les valeurs de départ viennent d'un seul PC de bureau : une prise wattmètre permet de les corriger.

## Fichiers

| Fichier | Rôle |
|---|---|
| `VeyOutKouran.pyw` | Démarrage |
| `coeur.py` | Calculs, historique, réglages |
| `windows.py` | Capteurs, icône, veille |
| `tarifs.py` | Relevé des tarifs |
| `serveur.py` | Serveur local, réservé à ce PC |
| `tableau.html` | Interface |
| `charte.txt` | Charte graphique |

Tests du calcul : `python tests/test_coeur.py`

## Sources des tarifs

Commission de régulation de l'énergie (CRE), EDF Réunion et Hello Watt.

## À venir

- Version à distribuer (Tauri et React), signée
- Cartes graphiques AMD et Intel, PC portables

Police Barlow sous licence OFL, voir `polices/LICENCE-OFL.txt`.

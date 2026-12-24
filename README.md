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

## Installer

1. Télécharge `Installer-VeyOutKouran-….exe` dans les [versions publiées](https://github.com/kaniar-lab/vey-out-kouran/releases/latest) et ouvre-le.
2. Réponds aux trois questions du premier lancement : type de PC, fournisseur, carte graphique.

Windows 10 (1809) ou plus récent, 64 bits. Rien d'autre à installer, pas besoin d'être administrateur. L'installateur n'est pas encore signé : si Windows affiche un avertissement, clique sur **Informations complémentaires**, puis **Exécuter quand même**.

L'icône près de l'horloge ouvre le tableau de bord ou quitte le logiciel. Pour désinstaller : Paramètres de Windows, Applications.

## Développer

Avec Python 3 sur Windows, sans autre bibliothèque : `pythonw VeyOutKouran.pyw`

L'installateur se construit avec Inno Setup 6 : `powershell -File installateur/construire.ps1`. À chaque envoi sur `main`, GitHub le construit puis l'essaie sur un Windows neuf ; une étiquette `v1.2.3` publie la version. Le numéro est dans `coeur.py`.

## Précision

C'est une **estimation**. La carte graphique est mesurée si elle est NVIDIA. Le processeur est estimé d'après sa charge, le reste d'après des valeurs fixes, réglables dans Réglages. Pour les autres cartes graphiques, c'est une valeur moyenne. Les valeurs de départ sont des ordres de grandeur, choisis selon le type de PC et le processeur : une prise wattmètre permet de les corriger.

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
| `installateur/` | Construction et essai de l'installateur |

Tests du calcul : `python tests/test_coeur.py`

## Sources des tarifs

Commission de régulation de l'énergie (CRE), EDF Réunion et Hello Watt.

## À venir

- Installateur signé
- Mesure des cartes graphiques AMD et Intel
- Essais sur PC portable
- Version Tauri et React

## Licence

Code sous licence [GPL v3](LICENSE) : tu peux l'utiliser, le modifier et le partager, à condition de garder cette licence et de publier le code des versions que tu distribues.

Le zourit (dossier `logo/`, fichiers `logo*.png`) est le logo de kaniar-lab : il est réservé et n'est pas couvert par cette licence. Police Barlow sous licence OFL, voir `polices/LICENCE-OFL.txt`.

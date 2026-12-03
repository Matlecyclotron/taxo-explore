# Espèce du jour

Un cadre e-ink [Pimoroni Inky Frame 7.3"](https://shop.pimoroni.com/) (Raspberry Pi Pico W) qui présente chaque jour une espèce animale de France métropolitaine : une photo en couleur à gauche, et à droite le nom commun, le nom latin, une courte description et les crédits.

Le Pico n'appelle aucune API. Un script PC prépare à l'avance le contenu de la carte microSD (une fiche texte et une photo JPEG par espèce). Le Pico lit l'heure (NTP), choisit l'espèce du jour et dessine l'écran.

**Projet en cours de développement.**

## Sources des données

| Donnée | Source |
|---|---|
| Liste des espèces, noms, classification | [TAXREF v18](https://www.gbif.org/dataset/0e61f8fe-7d25-4f81-ada7-d970bbb2c6d6), PatriNat (OFB-MNHN-CNRS-IRD), CC BY 4.0 |
| Présence en France métropolitaine | Observations [GBIF](https://www.gbif.org/) |
| Liens entre bases | [Wikidata](https://www.wikidata.org/) (CC0) |
| Textes | [Wikipédia](https://fr.wikipedia.org/) (CC BY-SA), fiches INPN |
| Photos | [Wikimedia Commons](https://commons.wikimedia.org/), [iNaturalist](https://www.inaturalist.org/), sous licences Creative Commons |

Ce dépôt ne contient **que le code**. Les données (TAXREF, réponses des API, photos) sont téléchargées par le script et ne sont jamais versionnées. Chaque photo est affichée avec son auteur et sa licence.

## Utilisation

```bash
pip install pillow requests
# Télécharger et décompresser TAXREF v18 (archive Darwin Core) dans data/dwca-taxref/ :
#   https://ipt.gbif.fr/archive.do?r=taxref
python pc/prepare_especes.py --stats
```

## Licence

Code sous licence [GNU GPL v3.0](LICENSE).

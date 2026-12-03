# Espèce du jour

Un cadre e-ink [Pimoroni Inky Frame 7.3"](https://shop.pimoroni.com/) (Raspberry Pi Pico W) qui présente chaque jour une espèce animale de France métropolitaine : une photo en couleur à gauche, et à droite le nom commun, le nom latin, le milieu de vie, une courte description et les crédits.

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

## Préparation des données (PC)

```bash
pip install pillow requests
python3 -m venv --system-site-packages .venv
.venv/bin/pip install "rembg[cpu]" anthropic "brotli>=1.2"
# Télécharger et décompresser TAXREF v18 (archive Darwin Core) dans data/dwca-taxref/ :
#   https://ipt.gbif.fr/archive.do?r=taxref
python pc/prepare_especes.py --stats              # sélection des espèces
.venv/bin/python pc/prepare_especes.py --photos   # textes, photos, planches-contact (pc/planches/)
.venv/bin/python pc/prepare_especes.py --milieux  # phrases « Milieu » rédigées par Claude (API Anthropic, payant)
.venv/bin/python pc/prepare_especes.py            # écrit sd/especes/
python pc/render_mockup.py                        # maquette PNG de l'écran du jour
```

Les phrases « Milieu » demandent un compte sur la console Anthropic (`ant auth login`, ou la variable `ANTHROPIC_API_KEY`). Sans elles, l'écran affiche une phrase tirée du code de milieu TAXREF.

## Installation sur l'Inky Frame

Non encore testée sur le matériel : les points à vérifier sont listés dans `CLAUDE.md`.

### 1. Flasher le firmware Pimoroni

Il faut le firmware MicroPython **de Pimoroni pour l'Inky Frame** (il contient `picographics`, `inky_frame` et `jpegdec`), pas le MicroPython standard du Pico W.

1. Télécharger le fichier `.uf2` pour l'Inky Frame sur la page des versions du dépôt GitHub [pimoroni/inky-frame](https://github.com/pimoroni/inky-frame/releases). La variante « with-filesystem », si elle existe, contient en plus des bibliothèques et des exemples.
2. Débrancher l'USB, maintenir le bouton **BOOTSEL** du Pico W (au dos de l'Inky Frame), rebrancher l'USB sur le PC, relâcher.
3. Un disque `RPI-RP2` apparaît : y copier le `.uf2`. Le Pico redémarre tout seul.
4. Vérifier :
   ```bash
   pip install mpremote
   mpremote exec "import picographics, jpegdec, inky_frame; print('ok')"
   ```
   Sous Linux, une erreur de droits sur `/dev/ttyACM0` se règle en ajoutant l'utilisateur au groupe `dialout` (`sudo adduser $USER dialout`, puis se reconnecter).

Reflasher une variante « with-filesystem » efface la mémoire du Pico, donc aussi les identifiants Wi-Fi enregistrés par le portail.

### 2. Copier le code

```bash
mpremote cp pico/*.py :         # 9 fichiers à la racine du Pico
mpremote cp -r pico/polices :   # police avec accents (dossier /polices)
mpremote ls
mpremote exec "import sdcard"   # s'il manque : mpremote mip install sdcard
```

Avec Thonny : interpréteur « MicroPython (Raspberry Pi Pico) », puis clic droit sur les fichiers et le dossier `polices` > « Upload to / ».

### 3. Préparer la carte microSD

1. Formater la carte en **FAT32** (32 Go au plus de préférence ; les données font environ 75 Mo).
2. Copier le **dossier** `sd/especes/` à la racine de la carte : elle doit contenir `especes/index.txt`, `especes/0000.txt`, `especes/0000.jpg`… (`sd/liste.txt` et `sd/milieux.txt` ne servent que sur le PC).
3. Éjecter la carte proprement et l'insérer dans l'Inky Frame.

### 4. Premier démarrage : configuration du Wi-Fi

Au premier démarrage, le cadre ne connaît pas la box : il affiche des instructions et crée le réseau Wi-Fi **TaxoExplore-Setup** (mot de passe `especes1`, affiché à l'écran). Avec un téléphone, se connecter à ce réseau : la page de configuration s'ouvre (sinon http://192.168.4.1). Choisir la box, taper son mot de passe, valider. Le cadre redémarre, se met à l'heure et affiche l'espèce du jour (30 à 40 s de rafraîchissement).

![Portail de configuration du Wi-Fi](pc/visuel_portail.png)

- Pour changer de box plus tard : maintenir le bouton **E** au démarrage.
- Sans réponse en 10 minutes, le cadre réessaie la box (utile après une coupure de courant, quand le cadre redémarre avant la box).
- On peut aussi renseigner `WIFI_SSID` et `WIFI_PASSWORD` dans `pico/config.py`.

### Suivi et mises à jour

- Cadre branché au PC, `mpremote` affiche les messages du programme ; Ctrl-C l'arrête, `mpremote reset` le relance.
- Nouveau code : relancer `mpremote cp pico/*.py :` (les identifiants Wi-Fi sont conservés).
- Nouvelles espèces : régénérer `sd/`, puis remplacer le dossier `especes/` de la carte.

## Licence

Code sous licence [GNU GPL v3.0](LICENSE).

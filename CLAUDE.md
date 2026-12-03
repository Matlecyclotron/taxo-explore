# CLAUDE.md — Écran « Espèce du jour »

Le propriétaire du projet (Mathieu) écrit en français : réponds en français.

## Objectif

Un cadre e-ink posé chez soi, alimenté sur secteur, qui présente **une espèce animale de France par jour** :
- **à gauche, en couleur :** une photo de l'espèce ;
- **à droite, en monochrome :** nom commun, nom latin, classification courte, quelques lignes de description, la date et les crédits (texte et photo).

Projet frère d'**astro-weather-hub** (système solaire + météo de l'espace), dont il reprend le matériel, l'outillage et plusieurs modules.

## Matériel

- Pimoroni **Inky Frame 7.3"** : Raspberry Pi Pico W, écran 800×480, 7 couleurs (noir, blanc, vert, bleu, rouge, jaune, orange), **lecteur de carte microSD**. Un rafraîchissement prend environ 30 à 40 s.
- Firmware **MicroPython Pimoroni pour Inky Frame**, qui fournit `picographics`, `inky_frame` et `jpegdec` (décodage JPEG avec tramage 7 couleurs).
- Les polices du firmware (`bitmap8`…) n'ont que l'ASCII : le projet a **sa propre police bitmap avec accents** (voir « Police avec accents »).

## État d'avancement (3 décembre 2026)

- **Étapes 0 à 7 faites** : sélection des espèces, liens, textes, photos, milieux (phrases IA), écriture de `sd/` (2 343 espèces), mise en page et maquettes, code du Pico (`main.py`, `sd.py`, `espece.py`, `layout.py`, `portail.py`).
- **Étape 8 (tests sur le matériel) en attente : Mathieu n'a pas encore reçu l'Inky Frame.** Rien n'a encore tourné sur un vrai Pico W ; tout le code Pico n'a été vérifié que sur PC (maquettes `pc/render_mockup.py`, test du portail `pc/test_portail.py`). La liste des points à vérifier est dans « Non testé / à vérifier » ci-dessous. À la réception : flasher le firmware Pimoroni, copier `pico/*.py`, copier `sd/especes/` sur la carte microSD, puis dérouler cette liste.
- Étape 9 (finitions) après les tests : ajustements de mise en page selon le rendu réel, README d'installation.

## Principe : tout est préparé sur le PC

Le Pico n'appelle **aucune API de données**. Un script PC fabrique à l'avance le contenu de la carte SD : une fiche texte et une photo JPEG par espèce. Le Pico ne fait que lire l'heure (NTP), choisir l'espèce du jour, lire ses deux fichiers et dessiner.

Raisons : les API de l'INPN sont instables depuis la cyberattaque contre le MNHN (été 2025), le Pico n'a qu'environ 200 ko de RAM libre, et retirer les accents, couper les textes ou redimensionner les images se fait bien mieux sur PC.

### Sources de données (côté PC uniquement)

| Besoin | Source | Remarques |
|---|---|---|
| Liste des espèces, nom commun, nom latin, classification | **TAXREF v18 publié sur GBIF** : archive Darwin Core `https://ipt.gbif.fr/archive.do?r=taxref` (`dwca-taxref-v4.17.zip`, licence **CC BY 4.0**), décompressée dans `data/dwca-taxref/`. Le site de l'INPN était en erreur 500 (décembre 2026). | `taxon.txt` (tabulé, ~709 000 lignes) : garder `taxonRank == "species"`, `kingdom == "Animalia"` (règne configurable), `taxonID == acceptedNameUsageID` (nom valide), `vernacularName` non vide. `taxonID` = cd_nom. `vernacularName` est au format « Salamandre tachetée (La) » : retirer l'article entre parenthèses. Classification : colonnes `phylum`, `class`, `order`, `family`. `vernacularname.txt` : noms alternatifs par langue et lieu. **Pas de statut de présence en métropole** dans cette archive (pas d'équivalent de la colonne `FR`) : voir « Présence en France ». |
| Présence en France métropolitaine | **GBIF** : facette `speciesKey` de `https://api.gbif.org/v1/occurrence/search` (`pc/gbif.py`) | Filtres : `country=FR`, coordonnées dans la boîte métropole + Corse, `occurrenceStatus=PRESENT`, sans spécimens vivants (zoos, aquariums) ni fossiles. L'API ignore `speciesKey.facetLimit` : utiliser `facetLimit` (1 000 au plus) et `facetOffset` (10 000 au plus), d'où un découpage récursif embranchement → classe → ordre. Les poissons osseux n'ont **pas de classe** dans le référentiel GBIF : ne jamais découper Chordata par classe sans vérifier les totaux. Lien GBIF → TAXREF via Wikidata (`P846`) ; les espèces sans lien Wikidata sont écartées (pas d'article ni de photo à trouver ensuite). Seuil `--min-obs` : **100 observations** (décision de Mathieu, étape 1). |
| Lien cd_nom → Wikipédia FR, image, iNaturalist | **Wikidata**, une requête SPARQL sur `https://query.wikidata.org/sparql` | Propriétés : `P3186` (TAXREF ID = cd_nom), `P18` (image Commons), `P3151` (iNaturalist taxon ID), `P846` (GBIF taxon ID), lien de site `frwiki`. |
| Texte court | **Wikipédia FR** : `https://fr.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&exsectionformat=wiki&redirects=1&titles={titre}` (`pc/textes.py`) | Introduction complète, complétée par la section « Description » (ou « Morphologie »…) si elle est courte. **Ne pas utiliser** `rest_v1/page/summary` : il ne renvoie que le premier paragraphe, souvent une seule phrase. Licence CC BY-SA. |
| Texte court (bonus) | **Fiche INPN** : `https://taxref.mnhn.fr/api/taxa/{cd_nom}/factsheet`, **avec l'en-tête `Accept: application/hal+json`** (sinon HTTP 406) | Champ `text` en HTML, par rubriques `<h4>` (Taille, Diagnose, Biologie et éthologie, Biogéographie et écologie…). 404 = pas de fiche (mis en cache). Les erreurs serveur ne sont pas mises en cache (API instable : relancer). Rubriques Diagnose → Biologie → Écologie mises bout à bout jusqu'à `TEXTE_MAX`. Prise **seulement si elle est vulgarisée** (voir « Choix du texte »). Créditer le champ `author`. |
| Milieu (code) | **API TAXREF** `https://taxref.mnhn.fr/api/taxa/{cd_nom}` (en-tête `Accept: application/hal+json`), champ `habitat` (`taxref.milieu`) | Absent de l'archive GBIF. Codes 1 à 8 : marin, eau douce, terrestre, marin et eau douce, marin et terrestre, eau saumâtre, continental, terrestre et eau douce (`taxref.MILIEUX`). Connu pour les 2 343 espèces (décembre 2026). Pas d'habitats détaillés (`/taxa/{id}/habitats` : 404). |
| Milieu (phrase) | **Claude** (API Anthropic, `claude-sonnet-5-5`, effort `low`, Message Batches API) à partir des seules sources en cache : code TAXREF, rubrique habitat INPN (`textes.habitat_inpn`), section habitat Wikipédia (`textes.habitat_wikipedia`), description affichée (`pc/milieux.py`) | Décision de Mathieu (étape 6). Une phrase de 130 caractères environ, sans fait ajouté ; le modèle répond `AUCUN` s'il n'y a rien de précis → repli sur une phrase tirée du code (`milieux.REPLIS`, crédit « TAXREF »). Cache `pc/cache/milieux-ia/<cd_nom>.json` avec l'empreinte de la demande (changer la consigne ou les sources = régénérer). Identifiants : profil `ant auth login` ou `ANTHROPIC_API_KEY`. Décembre 2026 : 1 715 phrases IA, 628 replis, environ 2,60 $. Relecture : `sd/milieux.txt`. |
| Photo | **iNaturalist** d'abord (`https://api.inaturalist.org/v1/taxa/{id1,id2,…}`, 30 identifiants par appel : `default_photo` puis `taxon_photos`, taille `large` = 1024 px), **Wikimedia Commons** (image P18, API `imageinfo` + `extmetadata`, 50 fichiers par appel) en secours (`pc/photos.py`) | Toujours relever l'auteur et la licence de **chaque** photo. Acceptées : CC (dont CC0) et domaine public ; refusées : `license_code` vide (tous droits réservés), licences non CC. Commons : JPEG seulement, taille minimale 400×480 (pas d'agrandissement). Taxon iNaturalist inactif : suivre `current_synonymous_taxon_ids`. |

### Choix du texte (décision de Mathieu, étape 3)

1. **Fiche INPN si elle est vulgarisée** : score de jargon (`textes.jargon`, termes de spécialiste pour 100 mots : pronotum, élytres, tibias, ponctuation, nageoire dorsale…) au plus `SEUIL_JARGON = 4`. Les fiches d'oiseaux sont presque toutes à 0 ; les clés de détermination d'insectes montent à 15-20.
2. Sinon **Wikipédia** (introduction + section Description).
3. Sinon, **la fiche INPN même technique** plutôt que de perdre l'espèce.
4. Sinon l'espèce est écartée (texte de moins de `TEXTE_MIN = 120` caractères).

La ligne `taille` vient de la fiche INPN quand elle existe, quelle que soit la source du texte. Mesure de décembre 2026 sur 2 473 espèces : 669 INPN vulgarisée, 1 670 Wikipédia, 10 INPN technique, 124 sans texte, soit **2 349 espèces avec un texte**. Après les photos (étape 4) : **2 343 espèces complètes** sur la carte SD (75 Mo).

Les statuts de conservation (Liste rouge, protection, BDC) **ne sont pas utilisés** : décision de Mathieu.

Toutes les requêtes HTTP du script envoient un **User-Agent descriptif** (exigé par Wikimedia), avec une pause entre deux appels, et mettent les réponses en cache dans `pc/cache/` pour ne jamais refaire un appel déjà fait.

## Architecture

```
pc/
  prepare_especes.py   # TAXREF + Wikidata + Wikipedia (+ INPN) + photos -> sd/
  render_mockup.py     # maquette PNG, FakePicoGraphics + FakeJPEG (Pillow)
  maquette*.png        # maquettes (non versionnées : photos de tiers)
  cache/               # réponses API brutes (non versionné)
data/                  # dwca-taxref/ : TAXREF v18 Darwin Core (non versionné)
sd/                    # contenu à copier à la racine de la carte SD (non versionné)
  liste.txt            # numéro, cd_nom, nom, latin (pour le PC seulement)
  especes/
    index.txt          # nombre=N, version=AAAA-MM-JJ, graine=...
    0000.txt 0000.jpg
    0001.txt 0001.jpg
    ...
pico/
  config.py            # Wi-Fi, fuseau (UTC_OFFSET, EU_DST), HEURE_RAFRAICHISSEMENT
  config_local.py      # vrais identifiants Wi-Fi (non versionné, importé par config.py)
  net.py               # Wi-Fi, NTP (sync_time, utc_now) — repris d'astro-weather-hub
  dates.py             # days_from_civil, civil_from_days, heure d'été UE, local_now — repris de spaceweather.py
  sd.py                # montage de la carte SD sur /sd
  espece.py            # choix de l'espèce du jour, lecture de NNNN.txt
  layout.py            # dessin 800x480
  police.py            # police bitmap avec accents (segments dessinés par rectangle)
  polices/             # sans-gras-1..4.bin (une par taille), LICENCE.txt — faits par pc/polices.py
  portail.py           # portail captif de configuration du Wi-Fi (indépendant du projet)
  main.py              # boucle principale
```

### Format d'une fiche `NNNN.txt`

Texte UTF-8 **avec accents**, limité aux caractères de la police du cadre (`polices.JEU`), une clé par ligne, lu ligne à ligne par le Pico :

```
nom=Moineau soulcie
latin=Petronia petronia
groupe=Oiseaux - Passeridae
taille=15 à 17 cm, 28 à 32 g
milieu=Dans les rochers, falaises et vieux murs ensoleillés du Midi, jusqu'à 1 500 m.
texte=Le plus grand des moineaux de France : tête large, gros bec couleur chair...
source_texte=Fiche INPN (J. Comolet-Tirman)
source_milieu=résumé IA d'après TAXREF, INPN, Wikipédia
photo=J.-C. de Massary, CC BY-NC-SA
```

`taille` est facultative (fiche INPN seulement). `milieu` et `source_milieu` : voir `pc/milieux.py` (exemple ci-dessus inventé pour illustrer le format). `groupe` = libellé français court (`prepare_especes.groupe` : ordre, puis classe, puis embranchement ; les reptiles n'ont pas de classe dans TAXREF) + famille latine. `texte` est coupé **sur une fin de phrase** à `TEXTE_MAX` caractères (environ 500 ; à ajuster d'après la maquette).

### Photos `NNNN.jpg`

Préparées par le script (`pc/photos.py`, décisions de Mathieu à l'étape 4) :
- **animal détouré** avec `rembg` (modèle `isnet-general-use`, téléchargé une fois dans `~/.rembg/`, environ 1,5 s par photo sur CPU), posé sur **fond blanc** (encre pure, sans tramage) ;
- cadre **centré sur l'animal** (boîte du masque + 10 % de marge) au rapport de la zone photo ; si le détourage échoue (masque < 2 % de l'image), recadrage central de la photo entière ;
- contraste ×1,15 et saturation ×1,30 sur l'animal, pour mieux passer le tramage ;
- dimensions **exactes** de la zone photo de `layout.py` (`photos.LARGEUR`, `photos.HAUTEUR`, 400×480 = `layout.PHOTO_W`, `layout.PHOTO_H` : les garder synchronisées), **JPEG baseline** (pas progressif, sinon `jpegdec` échoue), qualité 85.

Photos finales en cache dans `pc/cache/photos-finales/<cd_nom>.jpg` + `.json` (photo source, crédit). Vérification : planche-contact `pc/planches/planche_NN.png` (bordure rouge = détourage raté) ; photo ou espèce à écarter dans `pc/exclusions.txt` (`<cd_nom> <photo>` ou `<cd_nom> *`), puis relancer `--photos`. Le tramage 7 couleurs est fait par `jpegdec` sur le Pico, pas sur le PC.

### Choix de l'espèce du jour

L'ordre des espèces est **fixé une fois pour toutes sur le PC**, puis numéroté : tri sur `sha1("<GRAINE>-<cd_nom>")` (`prepare_especes.cle_ordre`), pseudo-aléatoire mais stable (écarter une espèce ne bouleverse pas l'ordre des autres, contrairement à un mélange). `sd/especes/` est reconstruit entièrement à chaque écriture (dossier temporaire puis remplacement), et chaque ligne est vérifiée (`cle=valeur`, caractères de la police seulement). Sur le Pico : `index = days_from_civil(date_locale) % N`. Déterministe, pas de `random`, pas de LCG, la même espèce toute la journée, aucune répétition avant N jours.

### Boucle `main.py`

Démarrage : Wi-Fi → NTP → Wi-Fi coupé. Puis, chaque jour : montage SD → choix de l'espèce → `layout.draw_screen(display, fiche, jpeg, chemin_jpeg, date)` → `display.update()` → attente jusqu'au lendemain à `HEURE_RAFRAICHISSEMENT` (heure locale) → remise à l'heure NTP (un échec est sans gravité : l'horloge interne continue). Un seul rafraîchissement par jour ; en cas d'erreur, bandeau rouge et nouvel essai 15 min plus tard.

### Portail de configuration du Wi-Fi (`pico/portail.py`)

Demandé par Mathieu (étape 7), **à reprendre tel quel dans astro-weather-hub** (le module n'importe rien du projet ; seul l'écran d'instructions, `layout.draw_portail`, est propre à chaque projet).
- Identifiants : `/wifi.txt` sur la flash du Pico (écrit par le portail), sinon `config.WIFI_SSID` s'il n'est pas le texte d'exemple.
- Le portail s'ouvre **au démarrage** si aucun identifiant n'est connu, si la connexion échoue, ou si le **bouton E** est maintenu (identifiants oubliés). Plus tard, une box injoignable ne l'ouvre pas (on garde l'horloge interne).
- Point d'accès `config.PORTAIL_NOM` protégé par `PORTAIL_MOT_DE_PASSE` (WPA2, affiché à l'écran : le mot de passe de la box ne circule pas en clair), page sur `http://192.168.4.1/`. Faux DNS (toute adresse → le Pico) et redirection 302 de toute autre page : les téléphones ouvrent le formulaire tout seuls. Liste des réseaux scannés (du plus fort au plus faible), champ « autre réseau », mot de passe.
- Après l'envoi : identifiants enregistrés, `machine.reset()`. Sans réponse en `PORTAIL_DELAI_MIN` minutes : `machine.reset()` aussi, pour réessayer la box (coupure de courant : le cadre redémarre souvent avant la box).
- Testé sous CPython (`python pc/test_portail.py` : DNS, redirections, formulaire, accents et caractères spéciaux du mot de passe, délai). Maquette de l'écran : `python pc/render_mockup.py --portail [--erreur "..."]`.

## Commandes

```bash
pip install pillow requests
python3 -m venv --system-site-packages .venv && .venv/bin/pip install "rembg[cpu]" anthropic "brotli>=1.2"   # détourage (étape 4), phrases de milieu (le Brotli 1.1 de Debian casse le SDK anthropic)
python pc/prepare_especes.py --taxref data/dwca-taxref --stats         # sélection des espèces (étape 1)
.venv/bin/python pc/prepare_especes.py                                  # remplit sd/ (toutes les espèces complètes)
.venv/bin/python pc/prepare_especes.py --nombre 365                     # seulement les 365 premières
.venv/bin/python pc/prepare_especes.py --milieux 20                     # essai : 20 phrases de milieu par IA, en direct
.venv/bin/python pc/prepare_especes.py --milieux                        # toutes les phrases manquantes, par lot (moitié prix)
python pc/prepare_especes.py --taxref data/dwca-taxref --apercu 20     # 20 fiches en texte, sans télécharger de photo
.venv/bin/python pc/prepare_especes.py --photos                          # textes + photos + planches-contact (pc/planches/)
python pc/render_mockup.py                                               # maquette de l'espèce du 2026-12-03
python pc/render_mockup.py --date 2027-06-10 --vive -o pc/maquette_juin_2027.png
python pc/render_mockup.py --index 42                                    # forcer une espèce
python pc/polices.py                                                     # régénère pico/polices/*.bin (après changement du jeu de caractères)
mpremote cp pico/*.py :                                                  # copie du code sur le Pico
mpremote cp -r pico/polices :                                            # et des polices (dossier /polices du Pico)
# puis copier le dossier sd/especes/ à la racine de la carte microSD
```

`--vive` utilise des couleurs saturées pour l'écran du PC. Sans cette option, la palette imite les encres réelles, plus ternes. Après chaque changement de mise en page, régénère `pc/maquette.png`, `pc/maquette_couleurs_vives.png` et `pc/maquette_juin_2027.png`, puis regarde le résultat.

### Police avec accents (`pico/police.py`, `pc/polices.py`)

Demandée par Mathieu (décembre 2026) : les polices du firmware n'ont que l'ASCII. `pico/police.py` et `pc/polices.py` sont **communs avec astro-weather-hub** (qui génère aussi la taille 5 : `--echelles 1 2 3 4 5`) : garder les copies identiques.
- `pc/polices.py` rend sur le PC chaque caractère de **DejaVu Sans Bold** (taille 9 px × `scale`, sans anticrénelage, exactement comme l'ancienne maquette) et l'enregistre en **segments horizontaux** dans `pico/polices/sans-gras-<scale>.bin` (scale 1 à 4, 11 à 38 Ko). Jeu de caractères : ASCII, Latin-1, Latin étendu A, ponctuation typographique (337 caractères, triés).
- `pico/police.py` garde en mémoire la table (6 octets par caractère, recherche par dichotomie), lit les dessins dans le fichier à la demande et les garde en cache ; chaque segment = un `d.rectangle(x, y, n, 1)`. Caractère absent → « ? ». Sans fichier de police → repli sur la police du firmware, accents retirés (`police.ascii`).
- La maquette PC passe par le même module : **le rendu PC est celui du cadre**.
- Licence : DejaVu (Bitstream Vera + domaine public), copiée dans `pico/polices/LICENCE.txt` ; les fichiers ne portent pas les noms « Bitstream » ni « Vera » (exigé pour les versions modifiées).
- Les phrases de milieu sont demandées au modèle avec le groupe et la description **sans accents** (comme lors de leur génération) : sinon leur empreinte change et tout serait à repayer.

## Règles de code

- `pico/*.py` doit rester **compatible MicroPython** : pas de `datetime`, pas de f-strings complexes, pas de `random`, pas de bibliothèque externe, pas de `json.load` sur de gros fichiers. La maquette PC importe ces modules **sans les modifier**.
- `layout.py` n'utilise que l'API PicoGraphics (`set_pen`, `clear`, `rectangle`, `circle`, `line`, `pixel`, `triangle`, `text`, `measure_text`) et `jpegdec`. Toute nouvelle primitive doit aussi être ajoutée à `FakePicoGraphics` / `FakeJPEG` dans `pc/render_mockup.py`.
- Lire les fiches **ligne à ligne** ; ne jamais charger un fichier entier dont la taille n'est pas bornée.
- Le filtrage des caractères (`textes.pour_affichage` → `polices.pour_police`), le nettoyage du HTML des fiches INPN et la coupe des textes se font **uniquement sur le PC**.
- Dans `layout.py`, tout texte passe par `_text` / `_width` (police du projet) ; jamais `d.text` directement.
- `FakeJPEG` (maquette) imite `jpegdec` avec Pillow : ouverture du fichier, conversion vers la palette 7 couleurs avec tramage Floyd-Steinberg, collage à (x, y).

## Décisions de design

Validées par Mathieu :
- Une espèce par jour, **animaux** de France métropolitaine (le règne reste un paramètre de `prepare_especes.py`).
- **Pas de statut de conservation** à l'écran.
- Sources : TAXREF pour la liste, GBIF pour la présence en métropole (au moins 100 observations), Wikidata pour les liens, fiche INPN vulgarisée ou Wikipédia FR pour le texte (voir « Choix du texte »), Commons ou iNaturalist pour les photos.

- Espèces retenues seulement si elles ont **à la fois** un texte et une photo sous licence CC.

Mise en page validée par Mathieu (étape 6, `pico/layout.py`) :
- Photo sur **fond blanc** (détourage), **panneau droit sombre** : fond noir, texte blanc, gris en damier (`_text_grey`). Couleur réservée à la photo, panneau **monochrome** (décision de Mathieu, étape 6 : d'abord essayé tout en clair).
- Photo 400×480 à gauche sur toute la hauteur, texte à droite (x = 414 à 784).
- **Pas d'horloge** : seule la date (« Jeudi 3 decembre 2026 », en gris) est affichée.
- De haut en bas : date, nom (taille 4, sinon 3 ou 2, deux lignes au plus), nom latin, groupe (gris), pointillés, « Taille : ... » (si connue), « Milieu : ... » (5 lignes au plus), texte (taille 2, coupé sur une fin de phrase s'il déborde), crédits en bas en petit (taille 1) : « Texte : ... », « Milieu : resume IA d'apres TAXREF, INPN, Wikipedia » (ou « TAXREF ») et « Photo : auteur, licence (source) ».
- Les 2 343 fiches tiennent toutes (vérifié sur les plus longues : nom de 54 caractères, texte de 501, crédits sur 2 lignes). Auteurs INPN raccourcis sur PC (`textes.auteur_inpn` : organismes entre parenthèses retirés, « X et al. » au-delà de 40 caractères).

## Licences et dépôt Git

- **Ne jamais versionner** `data/` (TAXREF), `pc/cache/`, `sd/`, `pc/planches/`, les maquettes `pc/maquette*.png` ni `.venv/` : les photos appartiennent à leurs auteurs, et on ne redistribue pas les données tierces (la version GBIF de TAXREF est en CC BY 4.0, mais les conditions de l'INPN interdisent de remettre en ligne le référentiel sans autorisation de PatriNat). Créditer « TAXREF v18, PatriNat (OFB-MNHN-CNRS-IRD), CC BY 4.0 ». Les mettre dans `.gitignore`. On versionne le **script** qui produit ces fichiers, pas les fichiers.
- Usage strictement personnel et non commercial : compatible avec les licences CC BY-NC et CC BY-NC-SA, **à condition d'afficher l'auteur et la licence** de chaque photo et la source de chaque texte.

## Non testé / à vérifier

À faire à l'étape 8, **dès réception du matériel** (pas encore reçu au 3 décembre 2026).

- Disponibilité réelle des API depuis le PC de Mathieu : `taxref.mnhn.fr/api` (souvent indisponible depuis la cyberattaque), Wikidata, Wikipédia, iNaturalist. Les formats de réponse de l'API TAXREF ont été déduits d'enregistrements de 2022 (paquet R `rtaxref`).
- ~~Noms des colonnes de TAXREF et présence en métropole~~ : vérifiés à l'étape 1 (décembre 2026). 12 176 espèces animales valides avec un nom français, 11 555 reliées à GBIF par Wikidata, 5 478 observées au moins 10 fois en métropole (4 038 au moins 100 fois).
- Nombre d'espèces animales qui ont à la fois un article Wikipédia FR, un lien Wikidata P3186 et une photo sous licence CC : étape 2 (décembre 2026), 2 473 des 4 038 espèces retenues ont un article frwiki et une source de photo (P18 ou P3151) ; la licence de chaque photo reste à vérifier (étape 4). Les insectes sont les plus touchés (1 238 sur 2 390).
- ~~Qualité des introductions Wikipédia~~ : réglé à l'étape 3 (texte complet de l'introduction + Description, `TEXTE_MIN = 120`).
- API exacte de `jpegdec` sur le firmware installé (`JPEG(display)`, `open_file()`, `decode(x, y, scale, dither=True)`), et montage de la carte SD (`sdcard.SDCard` sur `SPI(0)`, broches propres à l'Inky Frame).
- Rendu réel d'une photo tramée en 7 couleurs d'encre, surtout pour les espèces ternes (brun, gris).
- Mémoire pendant le décodage JPEG et le dessin, à mesurer avec `gc.mem_free()`.
- Portail sur le vrai Pico W : paramètres de `WLAN(AP_IF).config` (`ssid`/`key`, repli `essid`/`password`), adresse du point d'accès, ouverture automatique de la page sur Android et iPhone, `select.poll` sur deux sockets, `inky_frame.button_e.read()` au démarrage.
- Module `sdcard` présent dans le firmware Pimoroni et broches SPI0 de la carte SD (18, 19, 16, CS 22), d'après les exemples Pimoroni.
- Police du projet sur le Pico : durée du dessin (environ 7 000 `rectangle` par écran, estimé à moins d'une seconde), lecture des fichiers `/polices/*.bin`, `__file__` des modules. Lisibilité du gris tramé et des crédits en taille 1 (DejaVu Sans Bold 9 px sans anticrénelage). `layout.JPEG_SCALE_FULL = 0` suppose la valeur de `jpegdec.JPEG_SCALE_FULL`.

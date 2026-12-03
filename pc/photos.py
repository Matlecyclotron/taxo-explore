"""Photos des fiches : Wikimedia Commons (P18) ou iNaturalist (P3151).

Pour chaque photo on releve l'auteur et la licence ; seules les licences
Creative Commons (dont CC0) et le domaine public sont acceptees. La photo est
recadree et redimensionnee exactement a la zone photo de l'ecran, puis
enregistree en JPEG baseline (jpegdec refuse le JPEG progressif). Le tramage
7 couleurs est fait par jpegdec sur le Pico, pas ici.
"""

import io
import re
from html.parser import HTMLParser

from PIL import Image, ImageOps

from textes import pour_affichage
from web import get_bytes, get_json

# Zone photo de layout.py (photo a gauche sur toute la hauteur : proposition
# a valider a l'etape 6 ; garder ces valeurs synchronisees avec layout.py).
LARGEUR, HAUTEUR = 400, 480
QUALITE_JPEG = 85
# Point de recadrage (0..1) : un peu au-dessus du centre, la ou se trouve
# souvent la tete de l'animal sur les photos naturalistes.
CENTRAGE = (0.5, 0.45)

COMMONS = "https://commons.wikimedia.org/w/api.php"
INAT = "https://api.inaturalist.org/v1/taxa/"
LARGEUR_VIGNETTE = 960       # largeur demandee aux vignettes Commons
AUTEUR_MAX = 40              # caracteres du nom d'auteur affiche


# ------------------------------------------------------------ licences

def licence_commons(code, court):
    """'cc-by-sa-4.0' -> 'CC BY-SA 4.0' ; None si la licence n'est pas acceptee."""
    code = (code or "").lower()
    if code.startswith("cc-by") or code.startswith("cc0") or code in ("pd", "cc-pd"):
        if code.startswith("cc0"):
            return "CC0"
        if code in ("pd", "cc-pd"):
            return "domaine public"
        return (court or code).replace("Creative Commons", "CC").strip()
    return None


def licence_inat(code):
    """'cc-by-nc' -> 'CC BY-NC' ; None si tous droits reserves."""
    if not code:
        return None
    code = code.lower()
    if code == "cc0":
        return "CC0"
    if code.startswith("cc-"):
        return "CC " + code[3:].upper()
    return None


# ------------------------------------------------------------ auteurs

class _Texte(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux = []

    def handle_data(self, data):
        self.morceaux.append(data)


def _texte_html(h):
    p = _Texte()
    p.feed(h or "")
    p.close()
    return re.sub(r"\s+", " ", "".join(p.morceaux)).strip()


def nettoyer_auteur(auteur):
    a = _texte_html(auteur)
    a = re.sub(r"^(User|Utilisateur)\s*:\s*", "", a, flags=re.I)
    a = re.sub(r"\s*\((talk|discussion)\)", "", a, flags=re.I)
    a = pour_affichage(a).strip(" ,.;")
    if len(a) > AUTEUR_MAX:
        a = a[:AUTEUR_MAX - 3].rsplit(" ", 1)[0].rstrip(" ,;") + "..."
    return a or "auteur inconnu"


def auteur_inat(attribution):
    """'(c) Nikolai Vladimirov, some rights reserved (CC BY-NC), uploaded by X' -> nom."""
    a = attribution or ""
    m = re.match(r"\s*\(c\)\s*(.+?),\s*(some|all|no) rights reserved", a, re.I)
    if m:
        a = m.group(1)
    else:
        a = re.sub(r"\s*\(?(c|CC0)\)?\s*", " ", a.split(",")[0])
    return nettoyer_auteur(a)


# ------------------------------------------------------------ Commons

def infos_commons(fichiers):
    """{fichier: {"url", "largeur", "hauteur", "auteur", "licence"}} ou absent
    si le fichier n'est pas utilisable (pas un JPEG, licence refusee)."""
    fichiers = list(dict.fromkeys(fichiers))
    out = {}
    for i in range(0, len(fichiers), 50):
        lot = fichiers[i:i + 50]
        d = get_json(COMMONS, {
            "action": "query", "format": "json", "formatversion": 2,
            "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": LARGEUR_VIGNETTE,
            "iiextmetadatafilter": "Artist|LicenseShortName|License",
            "titles": "|".join("File:" + f for f in lot)}, espace="commons")
        normalise = {n["to"]: n["from"] for n in d.get("query", {}).get("normalized", [])}
        for p in d.get("query", {}).get("pages", []):
            if "imageinfo" not in p:
                continue
            ii = p["imageinfo"][0]
            nom = normalise.get(p["title"], p["title"])
            nom = nom.split(":", 1)[1] if ":" in nom else nom
            if ii.get("mime") != "image/jpeg":
                continue
            md = ii.get("extmetadata", {})
            lic = licence_commons(md.get("License", {}).get("value"),
                                  md.get("LicenseShortName", {}).get("value"))
            if not lic:
                continue
            out[nom] = {
                "source": "commons", "fichier": nom,
                "url": ii.get("thumburl") or ii["url"],
                "largeur": ii["width"], "hauteur": ii["height"],
                "auteur": nettoyer_auteur(md.get("Artist", {}).get("value")),
                "licence": lic,
            }
    return out


# ------------------------------------------------------------ iNaturalist

def _taxons_inat(ids):
    out = {}
    ids = [str(i) for i in dict.fromkeys(ids)]
    for i in range(0, len(ids), 30):
        d = get_json(INAT + ",".join(ids[i:i + 30]), espace="inat")
        for t in d.get("results", []):
            out[str(t["id"])] = t
    return out


def infos_inat(ids):
    """{id iNat demande: [photos utilisables...]}, photo par defaut en tete.

    Un taxon inactif (synonyme) est remplace par son taxon actuel.
    """
    taxons = _taxons_inat(ids)
    remplacement = {}
    for k, t in taxons.items():
        if not t.get("is_active", True) and t.get("current_synonymous_taxon_ids"):
            remplacement[k] = str(t["current_synonymous_taxon_ids"][0])
    if remplacement:
        actuels = _taxons_inat(remplacement.values())
        for k, k2 in remplacement.items():
            if k2 in actuels:
                taxons[k] = actuels[k2]
    out = {}
    for k, t in taxons.items():
        photos = []
        vues = set()
        brutes = [t.get("default_photo")] + [tp.get("photo") for tp in t.get("taxon_photos", [])]
        for ph in brutes:
            if not ph or ph.get("id") in vues:
                continue
            vues.add(ph.get("id"))
            lic = licence_inat(ph.get("license_code"))
            url = ph.get("url") or ""
            if not lic or "/square." not in url:
                continue
            dims = ph.get("original_dimensions") or {}
            w, h = dims.get("width") or 0, dims.get("height") or 0
            if w and h:                      # taille 'large' : 1024 px au plus
                f = min(1.0, 1024.0 / max(w, h))
                w, h = int(w * f), int(h * f)
            photos.append({
                "source": "inat", "fichier": "inat-%s" % ph["id"],
                "url": url.replace("/square.", "/large."),
                "largeur": w, "hauteur": h,
                "auteur": auteur_inat(ph.get("attribution")),
                "licence": lic,
            })
        out[k] = photos
    return out


# ------------------------------------------------------------ choix et image

def assez_grande(p):
    """La photo couvre la zone sans agrandissement."""
    return p["largeur"] >= LARGEUR and p["hauteur"] >= HAUTEUR


def candidats(e, commons, inat):
    """Photos utilisables pour l'espece e, par ordre de preference.

    iNaturalist d'abord (photo par defaut, puis les autres photos du taxon),
    Commons (P18) en secours : decision de Mathieu (etape 4).
    """
    out = []
    for i in e.get("inat", []):
        out += inat.get(str(i), [])
    out += [commons[f] for f in e.get("images", []) if f in commons]
    return [p for p in out if assez_grande(p)]


def credit(p):
    """'Zeynel Cebeci, CC BY-SA 4.0 (Commons)'"""
    nom = "Wikimedia Commons" if p["source"] == "commons" else "iNaturalist"
    return "%s, %s (%s)" % (p["auteur"], p["licence"], nom)


def image(p):
    """Image Pillow RGB telechargee (cache)."""
    espace = "photos-commons" if p["source"] == "commons" else "photos-inat"
    im = Image.open(io.BytesIO(get_bytes(p["url"], espace=espace)))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")


def recadrer(im, largeur=LARGEUR, hauteur=HAUTEUR):
    return ImageOps.fit(im, (largeur, hauteur), Image.LANCZOS, centering=CENTRAGE)


def jpeg_baseline(im):
    """Octets JPEG baseline (non progressif), qualite QUALITE_JPEG."""
    b = io.BytesIO()
    im.save(b, "JPEG", quality=QUALITE_JPEG, progressive=False, optimize=False,
            subsampling="4:2:0")
    return b.getvalue()


# ------------------------------------------------------------ detourage

# Modele rembg (telecharge une fois dans ~/.u2net). "isnet-general-use" :
# bon compromis qualite / vitesse sur CPU pour des animaux.
MODELE_DETOURAGE = "isnet-general-use"
MARGE_SUJET = 0.10           # marge autour de l'animal, en fraction du cadre
SUJET_MIN = 0.02             # masque < 2 % de l'image : detourage rate
CONTRASTE, SATURATION = 1.15, 1.30

_sessions = {}


def masque(im, modele=MODELE_DETOURAGE):
    """Masque de l'animal (image L, 0 = fond, 255 = sujet). Necessite rembg."""
    from rembg import new_session, remove
    if modele not in _sessions:
        _sessions[modele] = new_session(modele)
    m = remove(im, session=_sessions[modele], only_mask=True)
    return m.convert("L")


def cadre_sujet(m, largeur=LARGEUR, hauteur=HAUTEUR):
    """Fenetre (x0, y0, x1, y1) au rapport de l'ecran, centree sur le sujet,
    avec une marge ; None si le masque est trop petit (detourage rate)."""
    w, h = m.size
    binaire = m.point(lambda v: 255 if v >= 128 else 0)
    bbox = binaire.getbbox()
    if not bbox:
        return None
    surface = sum(binaire.histogram()[255:]) / float(w * h)
    if surface < SUJET_MIN:
        return None
    x0, y0, x1, y1 = bbox
    bw, bh = (x1 - x0) * (1 + 2 * MARGE_SUJET), (y1 - y0) * (1 + 2 * MARGE_SUJET)
    rapport = largeur / float(hauteur)
    cw = max(bw, bh * rapport)            # fenetre qui contient le sujet
    ch = cw / rapport
    if cw > w:                            # limitee par l'image
        cw, ch = w, w / rapport
    if ch > h:
        ch, cw = h, h * rapport
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    gx = min(max(cx - cw / 2, 0), w - cw)
    gy = min(max(cy - ch / 2, 0), h - ch)
    return (int(gx), int(gy), int(gx + cw), int(gy + ch))


def renforcer(im):
    from PIL import ImageEnhance
    im = ImageEnhance.Contrast(im).enhance(CONTRASTE)
    return ImageEnhance.Color(im).enhance(SATURATION)


FOND = (255, 255, 255)       # fond blanc : decision de Mathieu (etape 4)


def preparer_photo(im, fond=FOND, detourer=True,
                   largeur=LARGEUR, hauteur=HAUTEUR):
    """Image finale largeur x hauteur.

    Avec detourage : cadre centre sur l'animal, fond uni `fond`, animal
    renforce (contraste, saturation). Si le detourage echoue, recadrage
    central classique de la photo entiere, renforcee.
    Renvoie (image, detouree: bool).
    """
    from PIL import ImageFilter
    if detourer:
        m = masque(im)
        cadre = cadre_sujet(m, largeur, hauteur)
        if cadre:
            sujet = renforcer(im.crop(cadre)).resize((largeur, hauteur), Image.LANCZOS)
            mm = m.crop(cadre).resize((largeur, hauteur), Image.LANCZOS)
            mm = mm.filter(ImageFilter.GaussianBlur(0.8))
            uni = Image.new("RGB", (largeur, hauteur), fond)
            return Image.composite(sujet, uni, mm), True
    return renforcer(recadrer(im, largeur, hauteur)), False


# ------------------------------------------------------------ photo d'une espece

import json      # noqa: E402
import os        # noqa: E402

from web import CACHE   # noqa: E402

FINALES = os.path.join(CACHE, "photos-finales")


def lire_exclusions(chemin):
    """pc/exclusions.txt -> {cd_nom: set(fichiers exclus)} ; '*' = espece exclue.

    Une ligne par exclusion : '<cd_nom> <fichier>' (fichier tel qu'affiche sur
    la planche-contact, ex. inat-12345 ; un debut de nom suffit, la planche
    coupe les noms longs) ou '<cd_nom> *'. '#' = commentaire.
    """
    out = {}
    if not os.path.exists(chemin):
        return out
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.split("#", 1)[0].strip()
            if not ligne:
                continue
            cd, _, fichier = ligne.partition(" ")
            out.setdefault(int(cd), set()).add(fichier.strip() or "*")
    return out


def photo_espece(e, commons, inat, exclus=()):
    """Prepare la photo de l'espece e (premier candidat non exclu qui marche).

    Resultat en cache dans pc/cache/photos-finales/<cd_nom>.jpg et .json :
    {"chemin", "fichier", "credit", "detouree"} ; None si aucune photo.
    """
    if "*" in exclus:
        return None
    os.makedirs(FINALES, exist_ok=True)
    base = os.path.join(FINALES, str(e["cd_nom"]))
    for p in candidats(e, commons, inat):
        if any(p["fichier"].startswith(x) for x in exclus):
            continue
        if os.path.exists(base + ".json"):
            with open(base + ".json", encoding="utf-8") as f:
                meta = json.load(f)
            if meta["fichier"] == p["fichier"] and os.path.exists(base + ".jpg"):
                # credit recalcule (il peut changer sans changer la photo)
                return dict(meta, credit=credit(p), chemin=base + ".jpg")
        try:
            final, detouree = preparer_photo(image(p))
        except Exception as ex:          # image illisible ou telechargement rate
            print("  %d : photo %s ignoree (%s)" % (e["cd_nom"], p["fichier"], ex))
            continue
        with open(base + ".jpg", "wb") as f:
            f.write(jpeg_baseline(final))
        meta = {"fichier": p["fichier"], "credit": credit(p), "detouree": detouree}
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
        return dict(meta, chemin=base + ".jpg")
    return None

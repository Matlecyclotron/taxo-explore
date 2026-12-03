# Mise en page 800x480 de l'ecran "Espece du jour".
#
# A gauche la photo en couleur (JPEG 400x480 sur fond blanc, tramee par
# jpegdec), a droite un panneau sombre : texte blanc et gris trame sur noir.
#
# N'utilise que l'API PicoGraphics (set_pen, clear, rectangle, line, pixel,
# text, measure_text) et un objet JPEG (jpegdec) passe en parametre. Sur PC,
# pc/render_mockup.py fournit des imitations qui produisent un PNG.
# Textes avec accents : police bitmap de police.py (repli sur la police du
# firmware, sans accents, si les fichiers pico/polices/ manquent).

import dates
import police

# Palette Inky Frame 7.3" (index des encres)
BLACK, WHITE, GREEN, BLUE, RED, YELLOW, ORANGE = 0, 1, 2, 3, 4, 5, 6

# Photo sur fond blanc (detourage), panneau de texte sombre et monochrome.
# Couleur reservee a la photo.
FOND_PHOTO = WHITE
BG, FG = BLACK, WHITE           # panneau de droite

W, H = 800, 480
PHOTO_W, PHOTO_H = 400, 480     # = photos.LARGEUR, photos.HAUTEUR (pc/photos.py)
X0 = PHOTO_W + 14               # marge gauche du panneau texte
XR = W - 16                     # marge droite
LARG = XR - X0
Y_HAUT, Y_BAS = 16, H - 12

JPEG_SCALE_FULL = 0             # jpegdec.JPEG_SCALE_FULL

JOURS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre")


# ---------------------------------------------------------------- outils

def _text(d, s, x, y, scale=1, pen=FG):
    d.set_pen(pen)
    p = police.police(scale)
    if p:
        p.dessiner(d, s, int(x), int(y))
    else:
        d.text(police.ascii(s), int(x), int(y), -1, scale)


def _width(d, s, scale=1):
    p = police.police(scale)
    return p.largeur(s) if p else d.measure_text(police.ascii(s), scale)


def _text_grey(d, s, x, y, scale=2):
    """Texte gris : texte blanc dont 1 pixel sur 2 est eteint (damier)."""
    _text(d, s, x, y, scale, FG)
    w, h = _width(d, s, scale), 8 * scale
    d.set_pen(BG)
    for yy in range(int(y) - 3 * scale, int(y) + h + scale):   # accents compris
        for xx in range(int(x) + yy % 2, int(x) + w + 1, 2):
            d.pixel(xx, yy)


def _pointilles(d, x, y, w):
    d.set_pen(FG)
    for xx in range(x, x + w, 4):
        d.pixel(xx, y)


def lignes(d, texte, largeur, scale):
    """Coupe un texte en lignes de `largeur` pixels au plus (sur les espaces)."""
    out = []
    ligne = ""
    for mot in texte.split():
        essai = mot if not ligne else ligne + " " + mot
        if _width(d, essai, scale) <= largeur:
            ligne = essai
            continue
        if ligne:
            out.append(ligne)
        while _width(d, mot, scale) > largeur:      # mot plus long qu'une ligne
            i = len(mot) - 1
            while i > 1 and _width(d, mot[:i] + "-", scale) > largeur:
                i -= 1
            out.append(mot[:i] + "-")
            mot = mot[i:]
        ligne = mot
    if ligne:
        out.append(ligne)
    return out


def tenir(d, texte, largeur, scale, nmax):
    """Lignes du texte, limitees a nmax : on coupe alors sur la derniere fin
    de phrase qui tient (filet de securite : le PC coupe deja les textes)."""
    ls = lignes(d, texte, largeur, scale)
    if len(ls) <= nmax:
        return ls
    debut = " ".join(ls[:nmax])
    i = max(debut.rfind(". "), debut.rfind("! "), debut.rfind("? "))
    if debut[-1:] in ".!?":
        i = len(debut) - 1
    if i > len(debut) // 3:
        return lignes(d, debut[:i + 1], largeur, scale)
    ls = ls[:nmax]
    while ls[-1] and _width(d, ls[-1] + "...", scale) > largeur:
        ls[-1] = ls[-1][:-1]
    ls[-1] = ls[-1].rstrip(" ,;:") + "..."
    return ls


def date_texte(y, m, d):
    jour = "1er" if d == 1 else str(d)
    return "%s %s %s %d" % (JOURS[dates.jour_semaine(y, m, d)], jour, MOIS[m - 1], y)


# --------------------------------------------------------------- ecran

def draw_photo(d, jpeg, chemin):
    """Photo a gauche ; jpegdec fait le tramage 7 couleurs."""
    jpeg.open_file(chemin)
    jpeg.decode(0, 0, JPEG_SCALE_FULL, dither=True)


def draw_texte(d, fiche, date):
    y = Y_HAUT
    _text_grey(d, date_texte(*date), X0, y, 2)
    y += 34

    # Nom commun : grand si possible, sur 2 lignes au plus
    nom = fiche.get("nom", "?")
    for scale in (4, 3, 2):
        ls = lignes(d, nom, LARG, scale)
        if len(ls) <= 2:
            break
    for l in ls[:3]:
        _text(d, l, X0, y, scale)
        y += 8 * scale + 6
    y += 2
    for l in lignes(d, fiche.get("latin", ""), LARG, 2)[:2]:
        _text(d, l, X0, y, 2)
        y += 20
    for l in lignes(d, fiche.get("groupe", ""), LARG, 2)[:2]:
        _text_grey(d, l, X0, y, 2)
        y += 20
    y += 4
    _pointilles(d, X0, y, LARG)
    y += 12

    # Credits en bas, petits (scale 1), calcules du bas vers le haut
    credits = []
    if fiche.get("source_texte"):
        credits += lignes(d, "Texte : " + fiche["source_texte"], LARG, 1)
    if fiche.get("source_milieu"):
        credits += lignes(d, "Milieu : " + fiche["source_milieu"], LARG, 1)
    if fiche.get("photo"):
        credits += lignes(d, "Photo : " + fiche["photo"], LARG, 1)
    credits = credits[-5:]
    y_credits = Y_BAS - 11 * len(credits)
    for i, l in enumerate(credits):
        _text(d, l, X0, y_credits + 11 * i, 1)

    # Taille, milieu, puis description dans l'espace restant
    bas = y_credits - 8
    for cle, titre, nmax in (("taille", "Taille : ", 2), ("milieu", "Milieu : ", 5)):
        if fiche.get(cle):
            for l in tenir(d, titre + fiche[cle], LARG, 2, nmax):
                _text(d, l, X0, y, 2)
                y += 20
            y += 6
    for l in tenir(d, fiche.get("texte", ""), LARG, 2, (bas - y) // 20):
        _text(d, l, X0, y, 2)
        y += 20


def draw_screen(d, fiche, jpeg, chemin_jpeg, date):
    """fiche : dict lu par espece.lire_cles ; date : (annee, mois, jour)."""
    d.set_pen(FOND_PHOTO)
    d.clear()
    try:
        draw_photo(d, jpeg, chemin_jpeg)
    except Exception as e:          # photo absente ou illisible : texte seul
        _text(d, "Photo illisible", 20, H // 2, 2, BLACK)
        _text(d, str(e)[:40], 20, H // 2 + 24, 1, BLACK)
    d.set_pen(BG)
    d.rectangle(PHOTO_W, 0, W - PHOTO_W, H)
    draw_texte(d, fiche, date)


def draw_error(d, msg):
    """Petit bandeau d'erreur en bas de l'ecran, sans tout effacer."""
    d.set_pen(RED)
    d.rectangle(X0 - 14, H - 20, W - X0 + 14, 20)
    _text(d, msg[:60], X0 - 8, H - 16, 1, WHITE)


def draw_portail(d, nom, mot_de_passe, ip, erreur=None, delai_min=10):
    """Ecran du portail de configuration du Wi-Fi (voir portail.py)."""
    d.set_pen(BG)
    d.clear()
    x, y = 40, 30
    _text(d, "Configuration du Wi-Fi", x, y, 4)
    y += 50
    if erreur:
        ls = lignes(d, erreur, W - 2 * x, 2)[:2]
        d.set_pen(RED)
        d.rectangle(0, y - 6, W, 22 * len(ls) + 8)
        for l in ls:
            _text(d, l, x, y, 2, WHITE)
            y += 22
        y += 12
    else:
        _text_grey(d, "Le cadre ne connaît pas encore votre box.", x, y, 2)
        y += 34
    etapes = (
        ("1.", "Sur votre téléphone, connectez-vous au réseau Wi-Fi :"),
        (None, nom),
        (None, "mot de passe : " + mot_de_passe),
        ("2.", "Une page s'ouvre (sinon, allez sur http://%s )." % ip),
        ("3.", "Choisissez votre box, tapez son mot de passe, validez."),
    )
    for num, texte in etapes:
        if num:
            y += 10
            _text(d, num, x, y, 2)
            for l in lignes(d, texte, W - x - 70, 2):
                _text(d, l, x + 30, y, 2)
                y += 24
        else:
            _text(d, texte, x + 30, y, 3)
            y += 34
    y = H - 72
    _pointilles(d, x, y - 12, W - 2 * x)
    _text_grey(d, "Le cadre redémarre ensuite et affiche l'espèce du jour.", x, y, 2)
    _text_grey(d, "Sans réponse en %d min, il réessaie la box (coupure de courant)."
               % delai_min, x, y + 22, 2)
    _text_grey(d, "Pour changer de box plus tard : bouton E maintenu au démarrage.",
               x, y + 44, 2)

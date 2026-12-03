# Police bitmap avec accents (fichiers pico/polices/*.bin, faits par
# pc/polices.py a partir de DejaVu Sans Bold).
#
# Les polices du firmware (bitmap8...) n'ont que l'ASCII. Ici, chaque
# caractere est une liste de segments horizontaux, dessines avec
# d.rectangle(x, y, longueur, 1) : seule primitive PicoGraphics utilisee.
# En memoire : la table des caracteres (6 octets par caractere) ; les dessins
# sont lus dans le fichier a la demande et gardes pour les caracteres servis.
# Sans fichier de police, repli sur la police du firmware, accents retires.
#
# Module commun a taxo-explore et astro-weather-hub : garder les deux copies
# identiques.

try:
    _ICI = __file__.rsplit("/", 1)[0] if "/" in __file__ else ""
except NameError:
    _ICI = ""
DOSSIER = _ICI + "/polices"
NOM = "sans-gras-%d.bin"


class Police:
    def __init__(self, chemin):
        self.f = open(chemin, "rb")
        tete = self.f.read(6)
        if tete[:3] != b"PF1":
            raise ValueError("police invalide : %s" % chemin)
        self.n = tete[4] | (tete[5] << 8)
        self.table = self.f.read(6 * self.n)
        self.debut = 6 + 6 * self.n
        self.cache = {}

    def _chercher(self, code):
        """Position de `code` dans la table (dichotomie), ou -1."""
        t, bas, haut = self.table, 0, self.n - 1
        while bas <= haut:
            m = (bas + haut) // 2
            c = t[6 * m] | (t[6 * m + 1] << 8)
            if c == code:
                return m
            if c < code:
                bas = m + 1
            else:
                haut = m - 1
        return -1

    def glyphe(self, c):
        """(avance, segments) du caractere ; '?' s'il est absent."""
        g = self.cache.get(c)
        if g is None:
            i = self._chercher(ord(c))
            if i < 0:
                i = self._chercher(63)
            t = self.table
            pos = t[6 * i + 3] | (t[6 * i + 4] << 8)
            nb = t[6 * i + 5]
            self.f.seek(self.debut + 3 * pos)
            g = (t[6 * i + 2], self.f.read(3 * nb))
            self.cache[c] = g
        return g

    def largeur(self, texte):
        n = 0
        for c in texte:
            n += self.glyphe(c)[0]
        return n

    def dessiner(self, d, texte, x, y):
        for c in texte:
            avance, s = self.glyphe(c)
            for k in range(0, len(s), 3):
                d.rectangle(x + s[k + 1] - 128, y + s[k] - 128, s[k + 2], 1)
            x += avance


_polices = {}


def police(echelle):
    """Police pour `echelle` (1 a 4), ou None si son fichier manque."""
    if echelle not in _polices:
        try:
            _polices[echelle] = Police(DOSSIER + "/" + NOM % echelle)
        except OSError:
            _polices[echelle] = None
    return _polices[echelle]


_ASCII = {}
for _l, _cs in (("a", "àáâãäå"), ("A", "ÀÁÂÃÄÅ"), ("c", "ç"), ("C", "Ç"),
                ("e", "èéêë"), ("E", "ÈÉÊË"), ("i", "ìíîï"), ("I", "ÌÍÎÏ"),
                ("o", "òóôõöø"), ("O", "ÒÓÔÕÖØ"), ("u", "ùúûü"), ("U", "ÙÚÛÜ"),
                ("y", "ýÿ"), ("n", "ñ"), ("N", "Ñ"), ("oe", "œ"), ("OE", "Œ"),
                ("ae", "æ"), ("AE", "Æ"), ("'", "‘’"), ('"', "«»“”"),
                ("-", "–—"), ("...", "…"), (" ", "   ")):
    for _c in _cs:
        _ASCII[_c] = _l


def ascii(texte):
    """Repli pour la police du firmware : accents retires."""
    return "".join(c if ord(c) < 128 else _ASCII.get(c, "") for c in texte)

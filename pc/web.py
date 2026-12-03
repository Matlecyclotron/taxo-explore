"""Requetes HTTP polies et mises en cache (pc/cache/).

Chaque reponse JSON est enregistree une fois pour toutes : relancer le script
ne refait jamais un appel deja fait. Pause minimale entre deux appels au meme
hote, et User-Agent descriptif (exige par Wikimedia).
"""

import hashlib
import json
import os
import time
from urllib.parse import urlencode, urlsplit

import requests

ICI = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ICI, "cache")
USER_AGENT = ("taxo-explore/0.1 (ecran e-ink personnel, usage non commercial; "
              "https://github.com/Matlecyclotron/taxo-explore) python-requests")
PAUSE_S = 1.0

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_dernier_appel = {}


class ErreurHTTP(Exception):
    pass


def _chemin_cache(espace, url):
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return os.path.join(CACHE, espace, h[:2], h + ".json")


def _attendre(hote):
    t = _dernier_appel.get(hote)
    if t is not None:
        reste = PAUSE_S - (time.monotonic() - t)
        if reste > 0:
            time.sleep(reste)
    _dernier_appel[hote] = time.monotonic()


def get_json(url, params=None, espace="divers", timeout=120, essais=3,
             headers=None, absent_ok=False):
    """GET -> objet JSON, avec cache disque.

    absent_ok : un 404 est mis en cache et renvoie None (au lieu d'une erreur).
    """
    if params:
        url = url + ("&" if "?" in url else "?") + urlencode(params, doseq=True)
    chemin = _chemin_cache(espace, url)
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)["reponse"]

    hote = urlsplit(url).netloc
    erreur = None
    for essai in range(essais):
        _attendre(hote)
        try:
            r = _session.get(url, timeout=timeout, headers=headers)
        except requests.RequestException as e:
            erreur = e
            time.sleep(5 * (essai + 1))
            continue
        if r.status_code == 404 and absent_ok:
            donnees = None
            break
        if r.status_code in (429, 500, 502, 503, 504):
            erreur = ErreurHTTP("%s : HTTP %d" % (url, r.status_code))
            try:
                attente = int(r.headers.get("Retry-After", ""))
            except ValueError:
                attente = 0
            time.sleep(min(max(attente, 15 * (essai + 1)), 300))
            continue
        if r.status_code != 200:
            raise ErreurHTTP("%s : HTTP %d %s" % (url, r.status_code, r.text[:200]))
        donnees = r.json()
        break
    else:
        raise ErreurHTTP("%s : echec apres %d essais (%s)" % (url, essais, erreur))

    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"url": url, "date": time.strftime("%Y-%m-%d"), "reponse": donnees},
                  f, ensure_ascii=False)
    os.replace(tmp, chemin)
    return donnees


def get_bytes(url, espace="fichiers", timeout=120, essais=3):
    """GET -> octets (images), avec cache disque. Meme politesse que get_json."""
    h = hashlib.sha1(url.encode("utf-8")).hexdigest()
    chemin = os.path.join(CACHE, espace, h[:2], h)
    if os.path.exists(chemin):
        with open(chemin, "rb") as f:
            return f.read()
    hote = urlsplit(url).netloc
    erreur = None
    for essai in range(essais):
        _attendre(hote)
        try:
            r = _session.get(url, timeout=timeout)
        except requests.RequestException as e:
            erreur = e
            time.sleep(5 * (essai + 1))
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            erreur = ErreurHTTP("%s : HTTP %d" % (url, r.status_code))
            time.sleep(15 * (essai + 1))
            continue
        if r.status_code != 200:
            raise ErreurHTTP("%s : HTTP %d" % (url, r.status_code))
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin + ".tmp", "wb") as f:
            f.write(r.content)
        os.replace(chemin + ".tmp", chemin)
        return r.content
    raise ErreurHTTP("%s : echec apres %d essais (%s)" % (url, essais, erreur))
